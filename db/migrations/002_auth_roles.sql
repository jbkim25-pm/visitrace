-- =====================================================================
-- V-Copilot 마이그레이션 002 — 로그인 계정/역할 + 관리자 기록지 확인
-- 실행: Supabase 대시보드 > SQL Editor 에 전체 붙여넣고 Run (여러 번 실행해도 안전)
--
-- 1) nurses 테이블을 "직원 계정" 테이블로 확장
--    - role: admin(관리자) / center_head(센터장) / nurse(방문간호사)
--    - login_id / password_hash: 앱 로그인용 (비밀번호는 PBKDF2 해시만 저장)
--    - 관리자(admin)는 institution_id 가 비어 있어도 됨(전체 센터 관리)
--    visit_records.nurse_id 가 이미 nurses 를 참조하므로, 별도 테이블 대신
--    같은 테이블에 역할을 추가하는 방식을 택했다(기존 데이터/코드 호환).
--
-- 2) visit_records 에 관리자 확인(검토) 필드 추가
--    - 센터장/관리자가 기록지를 확인 처리하고 간호사에게 코멘트를 남긴다.
-- =====================================================================

alter table nurses add column if not exists role          text not null default 'nurse';
alter table nurses add column if not exists login_id      text;
alter table nurses add column if not exists password_hash text;
alter table nurses add column if not exists is_active     boolean not null default true;
alter table nurses add column if not exists last_login_at timestamptz;

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'nurses_role_check') then
    alter table nurses add constraint nurses_role_check
      check (role in ('admin', 'center_head', 'nurse'));
  end if;
end $$;

-- 로그인 아이디는 소문자로 정규화해서 저장한다(앱에서 처리). 중복 금지.
create unique index if not exists idx_nurses_login_id on nurses(login_id) where login_id is not null;
create index if not exists idx_nurses_role on nurses(role);

comment on table nurses is '직원 계정(관리자/센터장/방문간호사) — role 로 구분, 로그인 정보 포함';

alter table visit_records add column if not exists admin_reviewed    boolean not null default false;
alter table visit_records add column if not exists admin_reviewed_by uuid references nurses(id) on delete set null;
alter table visit_records add column if not exists admin_reviewed_at timestamptz;
alter table visit_records add column if not exists admin_comment     text;

create index if not exists idx_visit_records_institution on visit_records(institution_id);

-- ---------------------------------------------------------------------
-- 최초 관리자 계정은 로컬 PC에서 아래 스크립트로 만듭니다(비밀번호 해시 생성 필요).
--   python scripts/create_account.py --role admin --login-id admin --name "시스템관리자"
-- 이후 계정은 앱의 [계정 관리] 화면에서 등록합니다.
-- ---------------------------------------------------------------------
