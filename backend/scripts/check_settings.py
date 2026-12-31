"""
설정이 맞는지 읽기만으로 확인한다. DB 내용을 바꾸거나 메일을 보내지 않고, 값과 환자 정보도 출력하지 않는다.

    python backend/scripts/check_settings.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, db  # noqa: E402

failed = config.missing_settings()
print("빠진 설정:", ", ".join(failed) or "없음")
TABLES = {
    "institutions": "id,name,institution_code,manager_email", "nurses": "id,role,login_id,password_hash,is_active,must_change_password",
    "care_recipients": "id,ltci_grade,doctor_order_hospital", "visit_records": "id,status,health_management,admin_reviewed,file_name,recipient_signed_by",
    "visit_field_edits": "id", "email_logs": "id", "nurse_schedules": "id,alarm_minutes", "voice_download_requests": "id,kind,status", "terminology_dictionary": "term",
}
for table, columns in TABLES.items():
    try:
        r = db.client().from_(table).select(columns, count="exact").limit(1).execute()
        print(f"DB {table}: 정상 ({r.count}건)")
    except Exception as e:  # noqa: BLE001
        failed.append(table)
        print(f"DB {table}: 실패 ({type(e).__name__})")
sys.exit(1 if failed else 0)
