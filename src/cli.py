"""Seçici görüntü şifreleme, çözme ve doğrulama komutları."""

import argparse
import getpass
import json
from pathlib import Path

import cv2

from src.console import setup_console
from src.crypto_core import clip_box, WrongPasswordError
from src.detection import DEFAULT_PADDING, DETECTION_TYPES, detect_sensitive_regions_detailed, to_encryption_boxes
from src.image_io import load_image, load_encrypted_image, save_png, ImageFormatError
from src.metadata import (load_metadata, save_metadata, embed_metadata_in_png,
                          read_metadata_from_png)
from src.service import decrypt_regions as decrypt_image, encrypt_regions as encrypt_image, password_warnings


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
            command.add_argument("--auto", action="store_true", help="Otomatik bölge önerileri ekle.")
            command.add_argument("--auto-types", type=_parse_auto_types, default=DETECTION_TYPES,
                                 help="Virgülle ayrılmış tespit türleri: face,plate,text.")
            command.add_argument("--padding", type=float, default=DEFAULT_PADDING, help="Otomatik kutuların kenar payı.")
            command.add_argument("--review", action="store_true", help="Kutuları incele, düzenle ve onayla.")
            command.add_argument("--embed", action="store_true", help="Metadata bilgisini PNG içine göm.")
            command.add_argument("--out-dir", default="output/encrypted", help="Çıktı klasörü.")
        else:
            command.add_argument("--metadata", help="Metadata JSON dosyasının yolu.")
            command.add_argument("--out-dir", default="output/decrypted", help="Çıktı klasörü.")
    return parser


def _parse_auto_types(value):
    types = tuple(part.strip() for part in value.split(","))
    if any(kind not in DETECTION_TYPES for kind in types):
        raise argparse.ArgumentTypeError("Tespit türleri face, plate veya text olmalıdır.")
    return types


def read_password(args):
    """Parolayı terminalden ister; şifrelemede tekrarını denetler."""
    if args.password is not None:
        print("Uyarı: parolanın komut satırında verilmesi güvenli değildir", flush=True)
        password = args.password
    else:
        password = getpass.getpass("Parola: ")
        if args.command == "encrypt" and password != getpass.getpass("Parola (tekrar): "):
            raise ValueError("Parolalar eşleşmiyor.")
    if args.command == "encrypt":
        for warning in password_warnings(password):
            print(warning, flush=True)
    return password


def _select_boxes(image):
    print("Fareyle bölgeleri seçin ve seçimi tamamlamak için Esc tuşuna basın.", flush=True)
    try:
        selections = cv2.selectROIs("Bölgeleri seçin", image, showCrosshair=True)
        return [{"label": "region", "bbox": list(map(int, box))} for box in selections]
    finally:
        cv2.destroyAllWindows()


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
        boxes = _select_boxes(image)
    if not isinstance(boxes, list) or not boxes:
        raise ValueError("En az bir bölge seçilmelidir.")
    return boxes


def _manual_regions(boxes, image, source):
    height, width = image.shape[:2]
    regions = []
    for selection in boxes:
        box = clip_box(selection["bbox"], width, height)
        if box is not None:
            regions.append({"label": selection["label"], "bbox": box, "source": source, "score": None})
    return regions


def _print_regions(regions):
    print(" No | Etiket             | Kutu [x, y, w, h]         | Kaynak     | Skor", flush=True)
    for index, region in enumerate(regions, 1):
        score = "—" if region["score"] is None else f"{region['score']:.3f}"
        print(f"{index:3} | {region['label']:18} | {str(region['bbox']):24} | {region['source']:10} | {score}",
              flush=True)


def _show_regions(image, regions):
    if image.ndim == 2 or image.shape[2] == 1:
        preview = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    elif image.shape[2] == 4:
        preview = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    else:
        preview = image.copy()
    for index, region in enumerate(regions, 1):
        x, y, w, h = region["bbox"]
        color = (0, 220, 255)
        cv2.rectangle(preview, (x, y), (x + w - 1, y + h - 1), color, 2)
        cv2.putText(preview, str(index), (x, max(14, y)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
    title = "Bölge inceleme"
    print("Terminale dönmek için önizleme penceresinde bir tuşa basın veya pencereyi kapatın.", flush=True)
    try:
        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        cv2.imshow(title, preview)
        while cv2.waitKey(50) < 0 and cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) >= 1:
            pass
    finally:
        cv2.destroyAllWindows()


def _review_regions(image, regions):
    """Yalnızca açıkça onaylanan kutuları döndürür."""
    show_preview = True
    while True:
        if show_preview:
            _print_regions(regions)
            _show_regions(image, regions)
            show_preview = False
        print("Çıkarmak için kutu numaralarını girin, ekle, onay veya iptal yazın:", flush=True)
        try:
            answer = input().strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("İptal edildi.", flush=True)
            return []
        if not answer:
            print("1 3 → kutu çıkar, ekle → fareyle ekle, onay → şifrele, iptal → çık", flush=True)
            continue
        if answer == "onay":
            return regions
        if answer == "iptal":
            print("İptal edildi.", flush=True)
            return []
        if answer == "ekle":
            regions.extend(_manual_regions(_select_boxes(image), image, "fare"))
            show_preview = True
            continue
        try:
            removed = {int(number) for number in answer.replace(",", " ").split()}
        except ValueError:
            removed = set()
        if not removed or not all(1 <= number <= len(regions) for number in removed):
            print("Uyarı: Geçerli kutu numaraları girin.", flush=True)
            continue
        regions = [region for index, region in enumerate(regions, 1) if index not in removed]
        show_preview = True


def _encryption_boxes(args, image):
    if not args.auto and not args.review:
        return read_boxes(args, image)
    regions = []
    if args.auto:
        result = detect_sensitive_regions_detailed(image, enable=args.auto_types, padding=args.padding)
        regions.extend(result.regions)
        for notice in result.warnings:
            print(f"Uyarı: {notice}", flush=True)
    if args.labels or args.boxes is not None:
        source = "etiket" if args.labels else "koordinat"
        regions.extend(_manual_regions(read_boxes(args, image), image, source))
    elif args.select or not args.auto:
        regions.extend(_manual_regions(_select_boxes(image), image, "fare"))
    if args.review and regions:
        regions = _review_regions(image, regions)
    elif regions:
        _print_regions(regions)
    return to_encryption_boxes(regions)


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
    """Komutu yürütür; kutu yoksa veya onay verilmezse girdi hata kodu 4 döner."""
    setup_console()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "encrypt":
            image = load_image(args.image)
            boxes = _encryption_boxes(args, image)
            if not boxes:
                print("Uyarı: Şifreleme için geçerli veya onaylanmış kutu yok. Görüntü şifrelenmedi.", flush=True)
                return 4
            encrypted, metadata = encrypt_image(image, boxes, read_password(args))
            path = save_png(encrypted, Path(args.out_dir) / f"{Path(args.image).stem}_enc.png")
            metadata_path = save_metadata(metadata, path)
            if args.embed:
                embed_metadata_in_png(path, metadata)
            print(f"Şifrelenen bölge sayısı: {len(metadata['regions'])}")
            print(f"Görüntü: {path}\nMetadata: {metadata_path}")
            return 0
        if args.command == "decrypt" and not Path(args.image).exists():
            print(f"Dosya bulunamadı: {args.image}. Önce encrypt ile şifreleyin.", flush=True)
            return 4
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
