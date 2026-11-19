"""Seçici görüntü şifreleme, çözme ve doğrulama komutları."""

import argparse
import getpass
import json
from pathlib import Path

import cv2

from src.console import setup_console
from src.crypto_core import encrypt_image, decrypt_image, WrongPasswordError
from src.image_io import load_image, load_encrypted_image, save_png, ImageFormatError
from src.metadata import (load_metadata, save_metadata, embed_metadata_in_png,
                          read_metadata_from_png)


class CommandParser(argparse.ArgumentParser):
    """Argüman hatalarında girdi hatası çıkış kodunu kullanır."""

    def error(self, message):
        self.print_usage()
        self.exit(4, f"Girdi hatası: {message}\n")


def build_parser():
    """Üç alt komutun girdilerini tanımlar."""
    parser = CommandParser(description="AES tabanlı seçici görüntü şifreleme.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("encrypt", "decrypt", "verify"):
        command = commands.add_parser(name, help={
            "encrypt": "Bölgeleri şifrele.", "decrypt": "Görüntüyü çöz.",
            "verify": "Dosya yazmadan doğrula."}[name])
        command.add_argument("--image", required=True, help="Girdi görüntüsünün yolu.")
        command.add_argument("--password", help=argparse.SUPPRESS)
        if name == "encrypt":
            source = command.add_mutually_exclusive_group()
            source.add_argument("--labels", help="Etiket JSON dosyasının yolu.")
            source.add_argument("--boxes", help="Noktalı virgülle ayrılmış x,y,w,h kutuları.")
            source.add_argument("--select", action="store_true", help="Bölgeleri fareyle seç.")
            command.add_argument("--embed", action="store_true", help="Metadata bilgisini PNG içine göm.")
            command.add_argument("--out-dir", default="output/encrypted", help="Çıktı klasörü.")
        else:
            command.add_argument("--metadata", help="Metadata JSON dosyasının yolu.")
            command.add_argument("--out-dir", default="output/decrypted", help="Çıktı klasörü.")
    return parser


def read_password(args):
    """Parolayı terminalden ister; şifrelemede tekrarını denetler."""
    if args.password is not None:
        print("Uyarı: parolanın komut satırında verilmesi güvenli değildir")
        password = args.password
    else:
        password = getpass.getpass("Parola: ")
        if args.command == "encrypt" and password != getpass.getpass("Parola (tekrar): "):
            raise ValueError("Parolalar eşleşmiyor.")
    if args.command == "encrypt" and len(password) < 8:
        print("Uyarı: parola 8 karakterden kısa.")
    return password


def read_boxes(args, image):
    """Etiketlerden, koordinatlardan veya fare seçiminden kutuları alır."""
    if args.labels:
        labels = json.loads(Path(args.labels).read_text(encoding="utf-8"))
        entry = labels[Path(args.image).name]
        if entry["size"] != [image.shape[1], image.shape[0]]:
            raise ValueError("Etiket boyutu görüntüyle uyuşmuyor.")
        boxes = entry["boxes"]
    elif args.boxes is not None:
        boxes = [{"label": "region", "bbox": [int(value) for value in box.split(",")]}
                 for box in args.boxes.split(";")]
    else:
        try:
            selections = cv2.selectROIs("Bölgeleri seçin", image, showCrosshair=True)
            boxes = [{"label": "region", "bbox": list(map(int, box))} for box in selections]
        finally:
            cv2.destroyAllWindows()
    if not isinstance(boxes, list) or not boxes:
        raise ValueError("En az bir bölge seçilmelidir.")
    return boxes


def read_metadata(args):
    """Önce yan dosyayı, yalnızca yoksa gömülü üst veriyi okur."""
    if args.metadata:
        return load_metadata(args.metadata)
    if Path(args.image).with_suffix(".meta.json").exists():
        return load_metadata(args.image)
    return read_metadata_from_png(args.image)


def print_report(report):
    """Görüntü ve bölge doğrulama sonuçlarını gösterir."""
    print(f"Parola durumu: {'doğru' if report['password_ok'] else 'yanlış'}")
    print(f"Görüntü bütünlüğü: {'sağlam' if report['image_integrity_ok'] else 'BOZUK'}")
    for region in report["regions"]:
        marker = "✔" if region["success"] else "✘"
        print(f"{marker} {region['id']} ({region['label']}): {region['message']}")
    if not report["all_ok"]:
        print("UYARI: BÜTÜNLÜK DOĞRULANAMADI. Çözülen görüntü değiştirilmiş veriler içerebilir.")


def main(argv=None):
    """Komutu yürütür ve belgelenmiş çıkış kodunu döndürür."""
    setup_console()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "encrypt":
            image = load_image(args.image)
            boxes = read_boxes(args, image)
            encrypted, metadata = encrypt_image(image, boxes, read_password(args))
            if not metadata["regions"]:
                raise ValueError("Görüntü içinde geçerli bölge bulunamadı.")
            path = save_png(encrypted, Path(args.out_dir) / f"{Path(args.image).stem}_enc.png")
            metadata_path = save_metadata(metadata, path)
            if args.embed:
                embed_metadata_in_png(path, metadata)
            print(f"Şifrelenen bölge sayısı: {len(metadata['regions'])}")
            print(f"Görüntü: {path}\nMetadata: {metadata_path}")
            return 0
        encrypted = load_encrypted_image(args.image)
        metadata = read_metadata(args)
        decrypted, report = decrypt_image(encrypted, metadata, read_password(args))
        print_report(report)
        if not report["all_ok"]:
            print("HATA: Bütünlük doğrulaması başarısız. Çözülmüş görüntü kaydedilmedi.")
            return 3
        if args.command == "decrypt":
            path = save_png(decrypted, Path(args.out_dir) / f"{Path(args.image).stem}_dec.png")
            print(f"Çözülmüş görüntü: {path}")
        return 0
    except WrongPasswordError:
        print("Parola yanlış.")
        return 2
    except (ImageFormatError, OSError, ValueError, TypeError, KeyError, cv2.error) as error:
        print(f"Girdi/biçim/metadata hatası: {error}")
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
