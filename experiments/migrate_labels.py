"""Eski etiket dosyasını ve görüntü adlarını bir kez yeni biçime dönüştürür."""

import json
from pathlib import Path
import re
import shutil
import subprocess

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.console import setup_console

setup_console()


ROOT_DIR = Path(__file__).resolve().parent.parent
SELECTED_DIR = ROOT_DIR / "images" / "selected"


def rename_image(source_path, target_path):
    """Git ile izlenen görüntüleri git mv ile, diğerlerini doğrudan taşır."""
    git = shutil.which("git")
    if git and subprocess.run(
        [git, "ls-files", "--error-unmatch", "--", source_path.relative_to(ROOT_DIR).as_posix()],
        cwd=ROOT_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0:
        subprocess.run(
            [git, "mv", "--", str(source_path), str(target_path)],
            cwd=ROOT_DIR, check=True,
        )
    else:
        source_path.rename(target_path)


def main():
    old_path = SELECTED_DIR / "etiketler.json"
    new_path = SELECTED_DIR / "labels.json"
    if new_path.is_file() and not old_path.exists():
        print("Etiketler zaten dönüştürülmüş; herhangi bir işlem yapılmadı.")
        return
    if new_path.exists():
        raise FileExistsError("Her iki etiket dosyası da mevcut; yeni dosyanın üzerine yazılmadı.")

    with old_path.open(encoding="utf-8-sig") as file:
        old_labels = json.load(file)

    labels = {}
    renames = []
    for old_name, info in old_labels.items():
        if Path(old_name).name != old_name or "/" in old_name or "\\" in old_name:
            raise ValueError(f"Geçersiz görüntü dosyası adı: {old_name}")
        new_name = re.sub(r"^goruntu_(\d+)\.png$", r"image_\1.png", old_name)
        if new_name in labels:
            raise ValueError(f"Birden fazla görüntü aynı ada dönüşüyor: {new_name}")
        source_path = SELECTED_DIR / old_name
        target_path = SELECTED_DIR / new_name
        if source_path != target_path and source_path.exists() and target_path.exists():
            raise FileExistsError(f"Hedef görüntü zaten mevcut: {target_path}")
        if not source_path.is_file() and not target_path.is_file():
            raise FileNotFoundError(f"Görüntü bulunamadı: {source_path}")
        labels[new_name] = {
            "source_file": info["orijinal"],
            "size": info["boyut"],
            "boxes": [
                {"label": box["sinif"], "bbox": box["bbox"]}
                for box in info["kutular"]
            ],
        }
        if source_path != target_path and source_path.is_file():
            renames.append((source_path, target_path))

    for source_path, target_path in renames:
        rename_image(source_path, target_path)
        print(f"Görüntü yeniden adlandırıldı: {source_path.name} → {target_path.name}")

    with new_path.open("w", encoding="utf-8") as file:
        json.dump(labels, file, ensure_ascii=False, indent=2)
    print(f"Yeni etiket dosyası yazıldı: {new_path}")
    old_path.unlink()
    print(f"Eski etiket dosyası silindi: {old_path}")
    print(f"Dönüşüm tamamlandı: {len(labels)} görüntü.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Hata: {error}") from None
