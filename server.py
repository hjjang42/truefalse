import os
import re
from pathlib import Path

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory

load_dotenv(Path(__file__).parent / ".env")

app = Flask(__name__, static_folder=".")

SERVICE_KEY = os.environ.get("ODCLOUD_SERVICE_KEY", "")
BASE_URL = "https://api.odcloud.kr/api/nts-businessman/v1"

TAX_TYPE_CODES = {
    "01": "부가가치세 일반과세자",
    "02": "부가가치세 간이과세자",
    "03": "부가가치세 과세특례자",
    "04": "부가가치세 면세사업자",
    "05": "수익사업을 영위하지 않는 비영리법인이거나 고유번호가 부여된 단체, 국가기관 등",
    "06": "고유번호가 부여된 단체",
    "07": "부가가치세 간이과세자(세금계산서 발급사업자)",
}

B_STT_CODES = {
    "01": "계속사업자",
    "02": "휴업자",
    "03": "폐업자",
}

RBF_TAX_TYPE_CODES = {
    "01": "부가가치세 일반과세자",
    "02": "부가가치세 간이과세자",
    "07": "부가가치세 간이과세자(세금계산서 발급사업자)",
    "99": "해당없음",
}

NOT_REGISTERED_MSG = "국세청에 등록되지 않은 사업자등록번호입니다"


def normalize_b_no(value):
    if not value:
        return ""
    return re.sub(r"\D", "", str(value).strip())


def normalize_date(value):
    if not value:
        return ""
    return re.sub(r"\D", "", str(value).strip())


def format_date(value):
    if not value or len(value) != 8:
        return value or "-"
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}"


def code_label(code_map, code, fallback=""):
    if not code:
        return fallback or "-"
    return code_map.get(code, fallback or code)


def ensure_api_key():
    if not SERVICE_KEY:
        raise RuntimeError(
            "ODCLOUD_SERVICE_KEY가 설정되지 않았습니다. .env 파일을 확인해 주세요."
        )


def post_nts_api(path, body):
    ensure_api_key()
    response = requests.post(
        f"{BASE_URL}/{path}",
        params={"serviceKey": SERVICE_KEY, "returnType": "JSON"},
        json=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    status_code = payload.get("status_code")
    if status_code and status_code != "OK":
        raise RuntimeError(f"API 오류: {status_code}")
    return payload


def is_not_registered(item):
    tax_type = (item or {}).get("tax_type", "")
    return tax_type == NOT_REGISTERED_MSG or not item.get("b_stt_cd")


def enrich_status_item(item):
    if not item:
        return item

    enriched = dict(item)
    enriched["b_stt_label"] = code_label(B_STT_CODES, item.get("b_stt_cd"), item.get("b_stt"))
    enriched["tax_type_label"] = code_label(
        TAX_TYPE_CODES, item.get("tax_type_cd"), item.get("tax_type")
    )
    enriched["rbf_tax_type_label"] = code_label(
        RBF_TAX_TYPE_CODES, item.get("rbf_tax_type_cd"), item.get("rbf_tax_type")
    )
    enriched["end_dt_label"] = format_date(item.get("end_dt"))
    enriched["tax_type_change_dt_label"] = format_date(item.get("tax_type_change_dt"))
    enriched["invoice_apply_dt_label"] = format_date(item.get("invoice_apply_dt"))
    enriched["registered"] = not is_not_registered(item)
    return enriched


def enrich_validation_item(item):
    if not item:
        return item

    enriched = dict(item)
    enriched["valid_label"] = "일치" if item.get("valid") == "01" else "불일치"
    if item.get("status"):
        enriched["status"] = enrich_status_item(item["status"])
    return enriched


@app.get("/")
def index():
    return send_from_directory(".", "index.html")


@app.post("/api/status")
def api_status():
    data = request.get_json(silent=True) or {}
    b_no = normalize_b_no(data.get("b_no"))
    if not b_no or len(b_no) != 10:
        return jsonify({"error": "사업자등록번호 10자리를 입력해 주세요."}), 400

    try:
        payload = post_nts_api("status", {"b_no": [b_no]})
        items = payload.get("data") or []
        item = enrich_status_item(items[0] if items else None)
        if not item or not item.get("registered"):
            return jsonify(
                {
                    "found": False,
                    "message": "등록된 사업자가 없습니다.",
                    "raw": payload,
                }
            )
        return jsonify({"found": True, "data": item, "raw": payload})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.post("/api/validate")
def api_validate():
    data = request.get_json(silent=True) or {}
    b_no = normalize_b_no(data.get("b_no"))
    p_nm = (data.get("p_nm") or "").strip()
    start_dt = normalize_date(data.get("start_dt"))

    if not b_no or len(b_no) != 10:
        return jsonify({"error": "사업자등록번호 10자리를 입력해 주세요."}), 400
    if not p_nm:
        return jsonify({"error": "대표자성명을 입력해 주세요."}), 400

    business = {
        "b_no": b_no,
        "p_nm": p_nm,
        "start_dt": start_dt,
    }

    optional_fields = ("p_nm2", "b_nm", "corp_no", "b_sector", "b_type", "b_adr")
    for field in optional_fields:
        value = data.get(field)
        if value is not None:
            business[field] = str(value).strip()

    if not start_dt or len(start_dt) != 8:
        try:
            status_payload = post_nts_api("status", {"b_no": [b_no]})
            items = status_payload.get("data") or []
            item = enrich_status_item(items[0] if items else None)
            if not item or not item.get("registered"):
                return jsonify(
                    {
                        "found": False,
                        "verified": False,
                        "message": "등록된 사업자가 없습니다.",
                        "needs_start_dt": True,
                        "hint": "대표자성명 일치 여부 확인을 위해 개업일자(YYYYMMDD) 입력이 필요합니다.",
                    }
                )
            return jsonify(
                {
                    "found": True,
                    "verified": False,
                    "partial": True,
                    "message": "사업자등록번호는 국세청에 등록되어 있습니다. 대표자성명 일치 여부는 개업일자 입력 후 확인할 수 있습니다.",
                    "data": item,
                    "needs_start_dt": True,
                }
            )
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    try:
        payload = post_nts_api("validate", {"businesses": [business]})
        items = payload.get("data") or []
        item = enrich_validation_item(items[0] if items else None)

        if not item:
            return jsonify({"found": False, "message": "등록된 사업자가 없습니다."})

        if item.get("valid") != "01":
            status = item.get("status") or {}
            if is_not_registered(status):
                return jsonify(
                    {
                        "found": False,
                        "verified": False,
                        "message": "등록된 사업자가 없습니다.",
                        "data": item,
                    }
                )
            return jsonify(
                {
                    "found": True,
                    "verified": False,
                    "message": item.get("valid_msg") or "입력하신 정보와 일치하는 사업자를 확인할 수 없습니다.",
                    "data": item,
                }
            )

        return jsonify(
            {
                "found": True,
                "verified": True,
                "message": "입력하신 사업자 정보가 국세청 등록 정보와 일치합니다.",
                "data": item,
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.post("/api/partial")
def api_partial():
    data = request.get_json(silent=True) or {}
    b_no = normalize_b_no(data.get("b_no"))
    p_nm = (data.get("p_nm") or "").strip()
    start_dt = normalize_date(data.get("start_dt"))

    if not b_no and not p_nm:
        return jsonify({"error": "사업자등록번호 또는 대표자성명 중 하나 이상 입력해 주세요."}), 400

    if p_nm and not b_no:
        return jsonify(
            {
                "mode": "name_only",
                "supported": False,
                "message": "국세청 API는 대표자성명만으로 조회를 지원하지 않습니다. 사업자등록번호를 함께 입력해 주세요.",
            }
        )

    if b_no and len(b_no) != 10:
        return jsonify({"error": "사업자등록번호 10자리를 입력해 주세요."}), 400

    if b_no and not p_nm:
        try:
            payload = post_nts_api("status", {"b_no": [b_no]})
            items = payload.get("data") or []
            item = enrich_status_item(items[0] if items else None)
            if not item or not item.get("registered"):
                return jsonify(
                    {
                        "mode": "number_only",
                        "found": False,
                        "message": "등록된 사업자가 없습니다.",
                    }
                )
            return jsonify(
                {
                    "mode": "number_only",
                    "found": True,
                    "message": "사업자등록번호로 조회한 결과입니다.",
                    "data": item,
                }
            )
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    business = {"b_no": b_no, "p_nm": p_nm, "start_dt": start_dt}
    if not start_dt or len(start_dt) != 8:
        try:
            status_payload = post_nts_api("status", {"b_no": [b_no]})
            items = status_payload.get("data") or []
            item = enrich_status_item(items[0] if items else None)
            if not item or not item.get("registered"):
                return jsonify(
                    {
                        "mode": "both_partial",
                        "found": False,
                        "message": "등록된 사업자가 없습니다.",
                    }
                )
            return jsonify(
                {
                    "mode": "both_partial",
                    "found": True,
                    "verified": False,
                    "partial": True,
                    "message": "등록 상태는 확인되었습니다. 대표자성명 일치 확인은 개업일자 입력이 필요합니다.",
                    "data": item,
                }
            )
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    try:
        payload = post_nts_api("validate", {"businesses": [business]})
        items = payload.get("data") or []
        item = enrich_validation_item(items[0] if items else None)
        if not item or item.get("valid") != "01":
            status = (item or {}).get("status") or {}
            if not item or is_not_registered(status):
                return jsonify(
                    {
                        "mode": "both_partial",
                        "found": False,
                        "message": "등록된 사업자가 없거나 입력 정보가 일치하지 않습니다.",
                        "data": item,
                    }
                )
            return jsonify(
                {
                    "mode": "both_partial",
                    "found": True,
                    "verified": False,
                    "message": item.get("valid_msg") or "입력 정보가 등록 정보와 일치하지 않습니다.",
                    "data": item,
                }
            )
        return jsonify(
            {
                "mode": "both_partial",
                "found": True,
                "verified": True,
                "message": "사업자등록번호와 대표자성명이 등록 정보와 일치합니다.",
                "data": item,
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5060))
    app.run(host="0.0.0.0", port=port, debug=False)
