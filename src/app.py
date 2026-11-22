"""Seçici görüntü şifreleme için Streamlit arayüzü."""

import hashlib
import math
import sys
from pathlib import Path
from uuid import uuid4

import cv2
import pandas as pd
import streamlit as st

try:
    from streamlit_image_coordinates import streamlit_image_coordinates
except ModuleNotFoundError as error:
    if error.name != "streamlit_image_coordinates":
        raise
    streamlit_image_coordinates = None

PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src import detection, service
from src.crypto_core import clip_box
from src.image_io import ImageFormatError, decode_image, encode_png
from src.ui_helpers import box_from_corners, click_event_id, is_new_click, scale_click

LABELS = {"face": "Yüz", "plate": "Plaka", "text": "Metin", "other": "Diğer", "region": "Bölge"}
COLORS = {"face": (235, 156, 27), "plate": (21, 174, 67), "text": (210, 86, 170),
          "other": (0, 172, 255), "region": (0, 172, 255)}


@st.cache_resource
def _detector_cache():
    """Oturumlar arasında yalnızca dedektör nesnelerini paylaşır."""
    return {}


def _upload_key(upload):
    return None if upload is None else (upload.name, hashlib.sha256(upload.getvalue()).hexdigest())


def _reset_on_change(key, value, *fields):
    if st.session_state.get(key) != value:
        st.session_state[key] = value
        for field in fields:
            st.session_state.pop(field, None)


def _finish(*password_keys):
    # Oluşturulmuş widget'ın değeri ancak bir sonraki çalıştırmada değiştirilebilir.
    st.session_state["clear_passwords"] = password_keys
    st.rerun()


def _region_row(label, box, source, manual_id=None):
    return {"include": True, "label": LABELS[label], **dict(zip(("x", "y", "w", "h"), box)),
            "source": source, "manual_id": manual_id}


def _region_table(rows):
    return pd.DataFrame(rows, index=pd.RangeIndex(1, len(rows) + 1),
                        columns=["include", "label", "x", "y", "w", "h", "source", "manual_id"]).astype({
        "include": "boolean", "label": "string", "x": "Int64", "y": "Int64", "w": "Int64", "h": "Int64",
        "source": "string", "manual_id": "string",
    })


def _selected_regions(table, width, height):
    labels = {value: key for key, value in LABELS.items()}
    selected = []
    for index, row in zip(table.index, table.to_dict("records")):
        if not pd.isna(row["include"]) and not row["include"]:
            continue
        values = [row[key] for key in ("x", "y", "w", "h")]
        if any(pd.isna(value) or not math.isfinite(value) or value != int(value) for value in values):
            st.warning(f"{index}. satır atlandı. Dört tam sayı koordinat girin.")
            continue
        box = [int(value) for value in values]
        clipped = clip_box(box, width, height)
        if clipped is None:
            st.warning(f"{index}. satır atlandı. Kutu görüntü içinde pozitif bir alana sahip olmalıdır.")
            continue
        if clipped != box:
            st.warning(f"{index}. satır görüntü sınırına kırpıldı.")
        selected.append((index, {"label": labels.get(row["label"], "region"), "bbox": clipped}))
    return selected


def _preview_canvas(image, regions):
    if image.ndim == 2:
        canvas = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    elif image.shape[2] == 4:
        canvas = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    else:
        canvas = image.copy()
    for index, region in regions:
        x, y, w, h = region["bbox"]
        color = COLORS[region["label"]]
        cv2.rectangle(canvas, (x, y), (x + w - 1, y + h - 1), color, 2)
        cv2.putText(canvas, str(index), (x, max(15, y)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
    return canvas


def _replace_editor_rows(rows):
    # Düzenleyicinin bekleyen değişikliklerini koruyarak yeni bir tablo temeli kur.
    st.session_state["editor_rows"] = rows
    st.session_state["editor_revision"] = st.session_state.get("editor_revision", 0) + 1
    _forget_encryption()


def _draw_manual_box(canvas, table, width, height):
    st.subheader("Elle kutu ekle")
    label = st.selectbox("Yeni kutunun etiketi", ("face", "plate", "text", "other"), format_func=LABELS.get)
    state = st.session_state
    first = state.get("manual_first_point")
    rows = table.to_dict("records")
    manual_ids = set(table["manual_id"].dropna())
    history = [item for item in state.get("manual_history", []) if item in manual_ids]
    state["manual_history"] = history
    cancel, undo = st.columns(2)
    cancelled = cancel.button("Son noktayı iptal et", disabled=first is None)
    if cancelled:
        state.pop("manual_first_point", None)
        state.pop("manual_warning", None)
        first = None
    if undo.button("Son eklenen kutuyu geri al", disabled=not history):
        last_added = history.pop()
        _replace_editor_rows([row for row in rows if pd.isna(row["manual_id"]) or row["manual_id"] != last_added])
        st.rerun()

    if first is None:
        st.caption("Kutunun ilk köşesine tıklayın.")
    else:
        st.caption("Şimdi karşı köşeye tıklayın")
        marker_radius = max(5, round(max(width, height) / 160))
        cv2.circle(canvas, first, marker_radius + 2, (0, 0, 0), -1)
        cv2.circle(canvas, first, marker_radius, (0, 255, 255), -1)
    if warning := state.get("manual_warning"):
        st.warning(warning)

    scale = min(1, 1000 / width, 760 / height)
    if scale < 1:
        canvas = cv2.resize(canvas, (max(1, round(width * scale)), max(1, round(height * scale))),
                            interpolation=cv2.INTER_AREA)
    event = streamlit_image_coordinates(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB), width="content",
                                        cursor="crosshair", key=f"manual_image_{state['original_key']}")
    if not is_new_click(event, state.get("manual_last_event")):
        return
    state["manual_last_event"] = click_event_id(event)
    if cancelled:
        return
    state.pop("manual_warning", None)
    try:
        point = scale_click(event, width, height)
    except ValueError as error:
        state["manual_warning"] = str(error)
    else:
        if first is None:
            state["manual_first_point"] = point
        else:
            state.pop("manual_first_point", None)
            box = box_from_corners(first, point, width, height)
            if box is None:
                state["manual_warning"] = "Kutu eklenmedi. Görüntü içinde her kenar en az 4 piksel olmalıdır."
            else:
                manual_id = uuid4().hex
                history.append(manual_id)
                _replace_editor_rows([*rows, _region_row(label, box, "manual", manual_id)])
    st.rerun()


def _forget_encryption():
    st.session_state.pop("encrypted_output", None)
    st.session_state.pop("encrypt_error", None)


def _encrypt_tab():
    upload = st.file_uploader("Görüntü yükle", type=["png", "jpg", "jpeg"], key="original_upload")
    _reset_on_change("original_key", _upload_key(upload), "detection_result", "editor_revision",
                     "editor_rows", "manual_rows", "manual_first_point", "manual_last_event", "manual_history", "manual_warning",
                     "encrypted_output", "encrypt_error")
    image = None
    selected = []
    if upload is not None:
        try:
            image, image_format = decode_image(upload.getvalue(), allowed_formats=("PNG", "JPEG"))
            if image.dtype.name != "uint8":
                raise ImageFormatError("Şifreleme için 8 bitlik PNG veya JPEG görüntü yükleyin.")
        except ImageFormatError as error:
            st.error(str(error))
            image = None
        else:
            if image_format == "JPEG":
                st.info("Girdi JPEG. Şifreli çıktı kayıpsız PNG olarak indirilecek.")
            selected = _edit_regions(image)

    password = st.text_input("Parola", type="password", key="encrypt_password")
    repeat = st.text_input("Parola tekrarı", type="password", key="encrypt_repeat")
    if selected or password or repeat:
        for warning in service.password_warnings(password):
            st.warning(warning)
        classes = [name for name, present in (
            ("küçük harf", any(c.islower() for c in password)), ("büyük harf", any(c.isupper() for c in password)),
            ("rakam", any(c.isdigit() for c in password)),
            ("sembol", any(not c.isalnum() and not c.isspace() for c in password)),
        ) if present]
        st.caption(f"{len(password)} karakter · {', '.join(classes) or 'Karakter sınıfı bulunamadı'}")
    if password != repeat:
        st.warning("Parolalar eşleşmiyor.")
    embed = st.checkbox("Metadata'yı PNG'ye göm", on_change=_forget_encryption)
    if st.button("Şifrele", key="encrypt_action", type="primary", disabled=not selected or password != repeat):
        _forget_encryption()
        try:
            st.session_state["encrypted_output"] = service.encrypt_to_bytes(
                image, [region for _, region in selected], password, embed)
        except (ImageFormatError, ValueError, OSError) as error:
            st.session_state["encrypt_error"] = str(error)
        finally:
            _finish("encrypt_password", "encrypt_repeat")

    if error := st.session_state.get("encrypt_error"):
        st.error(error)
    if output := st.session_state.get("encrypted_output"):
        encrypted, metadata, summary = output
        stem = Path(upload.name).stem
        st.metric("Şifreleme süresi", f"{summary['elapsed_ms']:.1f} ms")
        st.image(encrypted, caption=f"Şifreli görüntü · {summary['region_count']} bölge")
        st.download_button("Şifreli PNG’yi indir", encrypted, f"{stem}_enc.png", "image/png")
        if metadata is not None:
            st.download_button("Metadata JSON’u indir", metadata, f"{stem}_enc.meta.json", "application/json")


def _edit_regions(image):
    height, width = image.shape[:2]
    controls = st.columns(3)
    enabled = tuple(label for control, label in zip(controls, detection.DETECTION_TYPES)
                    if control.checkbox(LABELS[label], value=True, key=f"detect_{label}"))
    padding = st.slider("Kenar payı", 0.0, 0.5, detection.DEFAULT_PADDING, 0.05, format="%.2f")
    if st.button("Tespit et", disabled=not enabled):
        result = detection.detect_sensitive_regions_detailed(
            image, enable=enabled, padding=padding, detector_cache=_detector_cache())
        st.session_state["detection_result"] = result
        manual_rows = st.session_state.get("manual_rows", [])
        _replace_editor_rows([*(_region_row(region["label"], region["bbox"], region["source"])
                                for region in result.regions), *manual_rows])
    result = st.session_state.get("detection_result")
    if result is not None:
        for warning in result.warnings:
            st.warning(warning)
        st.metric("Tespit süresi", f"{result.total_ms:.1f} ms")
    st.caption(f"{width} × {height} piksel · Sol üst (0, 0) · x: 0–{width - 1} · y: 0–{height - 1} · w/h: piksel")
    if streamlit_image_coordinates is None:
        st.info("Tıklayarak kutu ekleme bileşeni kurulu değil. Kutuları gelişmiş koordinat tablosundan ekleyebilirsiniz.")
    with st.expander("Gelişmiş · koordinat tablosu", expanded=streamlit_image_coordinates is None):
        table = st.data_editor(
            _region_table(st.session_state.get("editor_rows", [])),
            key=f"regions_{st.session_state['original_key']}_{st.session_state.get('editor_revision', 0)}",
            num_rows="dynamic", hide_index=False, disabled=["source", "manual_id"], on_change=_forget_encryption,
            column_config={"_index": "Satır", "manual_id": None,
                           "include": st.column_config.CheckboxColumn("Dahil et", default=True),
                           "label": st.column_config.SelectboxColumn("Etiket", options=list(LABELS.values()), default="Bölge"),
                           "source": st.column_config.TextColumn("Kaynak", default="manual"),
                           **{name: st.column_config.NumberColumn(name, step=1) for name in ("x", "y", "w", "h")}},
        )
    selected = _selected_regions(table, width, height)
    st.session_state["manual_rows"] = table.loc[table["source"].fillna("manual") == "manual"].to_dict("records")
    canvas = _preview_canvas(image, selected)
    if streamlit_image_coordinates is None:
        st.image(encode_png(canvas), caption="Dahil edilen bölgeler · numaralar tablo satırlarıyla eşleşir.")
    else:
        _draw_manual_box(canvas, table, width, height)
    return selected


def _decrypt_tab():
    upload = st.file_uploader("Şifreli PNG yükle", type=["png", "jpg", "jpeg"], key="encrypted_upload")
    metadata = st.file_uploader("Metadata JSON (PNG’ye gömülmemişse)", type=["json"], key="metadata_upload")
    _reset_on_change("encrypted_key", (_upload_key(upload), _upload_key(metadata)), "decrypted_output", "decrypt_error")
    password = st.text_input("Çözme parolası", type="password", key="decrypt_password")
    actions = st.columns(2)
    verify = actions[0].button("Doğrula", disabled=upload is None)
    decrypt = actions[1].button("Çöz", type="primary", disabled=upload is None)
    if verify or decrypt:
        st.session_state.pop("decrypted_output", None)
        st.session_state.pop("decrypt_error", None)
        try:
            args = upload.getvalue(), metadata.getvalue() if metadata is not None else None, password
            if verify:
                report = service.verify_from_bytes(*args)
                data = None
            else:
                image, report = service.decrypt_from_bytes(*args)
                data = encode_png(image) if image is not None else None
            st.session_state["decrypted_output"] = report, data
        except (ImageFormatError, ValueError, OSError) as error:
            st.session_state["decrypt_error"] = str(error)
        finally:
            _finish("decrypt_password")

    if error := st.session_state.get("decrypt_error"):
        st.error(error)
    if output := st.session_state.get("decrypted_output"):
        report, data = output
        _show_report(report)
        if report["all_ok"] and data is not None:
            st.image(data, caption="Çözülmüş görüntü")
            st.download_button("Çözülmüş PNG’yi indir", data, f"{Path(upload.name).stem}_dec.png", "image/png")


def _show_report(report):
    st.write(f"Parola durumu: {'doğru' if report['password_ok'] else 'yanlış'}")
    integrity = report["image_integrity_ok"]
    status = "denetlenmedi" if integrity is None else "sağlam" if integrity else "bozuk"
    st.write(f"Görüntü bütünlüğü: {status}")
    if report["regions"]:
        st.dataframe([{"Bölge": row["id"], "Etiket": LABELS.get(row["label"], row["label"]),
                       "Durum": "Başarılı" if row["success"] else "Başarısız", "Açıklama": row["message"]}
                      for row in report["regions"]], hide_index=True)
    if report["all_ok"]:
        st.success("Bütünlük doğrulandı.")
    elif integrity is not None:
        st.error("Bütünlük doğrulaması başarısız. Çözülmüş görüntü sunulmadı.")


def main():
    """Arayüzü ve iki işlem sekmesini gösterir."""
    st.set_page_config(page_title="Seçici görüntü şifreleme", layout="wide")
    for key in st.session_state.pop("clear_passwords", ()):
        st.session_state[key] = ""
    st.title("Seçici görüntü şifreleme")
    encrypt_tab, decrypt_tab = st.tabs(["Şifrele", "Çöz / Doğrula"])
    with encrypt_tab:
        _encrypt_tab()
    with decrypt_tab:
        _decrypt_tab()


if __name__ == "__main__":
    main()
