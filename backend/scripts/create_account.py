"""
직원 로그인 계정 생성 / 비밀번호 재설정 스크립트 (주로 최초 관리자 계정용)

사전 준비: Supabase SQL Editor 에서 db/migrations/002_auth_roles.sql 실행

사용 예:
    # 최초 시스템관리자 (소속 센터 없이 전체 관리, 계정 발급)
    python backend/scripts/create_account.py --role sysadmin --login-id admin --name "시스템관리자"

    # 센터장 (센터명으로 소속 지정)
    python backend/scripts/create_account.py --role center_head --login-id center01 --name "김센터장" --institution "행복방문간호센터"

    # 이미 있는 계정의 비밀번호 다시 지정 (사용 중지된 계정이면 다시 사용 가능으로 바꾼다)
    python backend/scripts/create_account.py --login-id admin --reset-password

비밀번호는 실행 중에 입력받는다(화면/히스토리에 남지 않음). 입력하는 글자는 화면에 보이지 않으므로
한/영 키가 '영문' 상태인지 먼저 확인한다.
이후 계정은 앱의 [계정 관리] 화면에서 만드는 것을 권장한다.
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db  # noqa: E402
from app import accounts  # noqa: E402


def _ask_password() -> str | None:
    """비밀번호를 두 번 입력받아 규칙을 통과하면 반환, 아니면 안내를 출력하고 None."""
    print("※ 입력하는 글자는 화면에 보이지 않습니다. 한/영 키가 '영문'인지 확인하세요.")
    password = getpass.getpass("비밀번호 (8자 이상, 영문+숫자): ")
    problem = accounts.password_problem(password)
    if problem:
        print(problem)
        return None
    if password != getpass.getpass("비밀번호 확인: "):
        print("비밀번호 확인이 일치하지 않습니다.")
        return None
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description="VisiTrace 직원 로그인 계정 생성 / 비밀번호 재설정")
    parser.add_argument("--role", choices=list(accounts.ALL_ROLES))
    parser.add_argument("--login-id", required=True)
    parser.add_argument("--name")
    parser.add_argument("--institution", help="소속 센터명 (센터장/간호사는 필수)")
    parser.add_argument("--email")
    parser.add_argument("--reset-password", action="store_true",
                        help="이미 있는 계정의 비밀번호만 다시 지정 (--login-id 만 필요)")
    args = parser.parse_args()

    login_id = accounts.normalize_login_id(args.login_id)
    existing = db.get_account_with_hash(login_id)

    if args.reset_password:
        if not existing:
            print(f"'{login_id}' 아이디의 계정이 없습니다.")
            return 1
        password = _ask_password()
        if password is None:
            return 1
        db.update_account(
            existing["id"],
            {"password_hash": accounts.hash_password(password), "is_active": True, "must_change_password": False},
        )
        print(f"비밀번호가 변경되었습니다: {existing['name']} "
              f"({accounts.ROLE_LABELS.get(existing['role'], existing['role'])}) / 아이디 {login_id}")
        return 0

    if not args.role or not args.name:
        parser.error("계정을 만들려면 --role 과 --name 이 필요합니다. (비밀번호만 바꾸려면 --reset-password)")

    problem = accounts.login_id_problem(args.login_id)
    if problem:
        print(problem)
        return 1
    if existing:
        print(f"'{login_id}' 는 이미 사용 중인 아이디입니다. "
              f"비밀번호를 다시 지정하려면 --login-id {login_id} --reset-password 로 실행하세요.")
        return 1

    institution_id = None
    if args.institution:
        match = [i for i in db.list_institutions() if i["name"] == args.institution]
        if not match:
            print(f"'{args.institution}' 센터를 찾을 수 없습니다.")
            return 1
        institution_id = match[0]["id"]
    elif args.role != accounts.SYSADMIN:
        print("방문간호사·센터장·관리자 계정은 --institution 으로 소속 센터를 지정해야 합니다.")
        return 1

    password = _ask_password()
    if password is None:
        return 1

    created = db.create_account({
        "name": args.name,
        "email": args.email,
        "role": args.role,
        "institution_id": institution_id,
        "login_id": login_id,
        "password_hash": accounts.hash_password(password),
        "is_active": True,
    })
    print(f"계정이 생성되었습니다: {created['name']} ({accounts.ROLE_LABELS[args.role]}) / 아이디 {created['login_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
