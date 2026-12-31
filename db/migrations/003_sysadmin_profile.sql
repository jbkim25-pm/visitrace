-- =====================================================================
-- V-Copilot 마이그레이션 003 — 시스템관리자 역할 + 내 정보(프로필) 수정
-- 실행: Supabase 대시보드 > SQL Editor 에 전체 붙여넣고 Run (여러 번 실행해도 안전)
--
-- 1) 역할 정리
--    - sysadmin(시스템관리자): 서비스 운영자. 이용(결제) 확인 후 계정을 발급하고 모든 화면을 쓴다.
--    - admin(관리자)        : 센터 소속 관리자. 센터장과 같은 범위(자기 센터)만 관리한다.
--    기존에 소속 센터 없이 만든 admin 계정(전체 관리용)은 sysadmin 으로 바꾼다.
--
-- 2) 처음 받은 비밀번호 변경 강제: must_change_password
--    시스템관리자가 계정을 만들거나 비밀번호를 초기화하면 true → 로그인 후 '내 정보'에서 바꿔야 한다.
--
-- 3) 사용자가 직접 고치는 정보: 직원 전화번호, 센터 주소/전화번호
-- =====================================================================

alter table nurses drop constraint if exists nurses_role_check;
alter table nurses add constraint nurses_role_check
  check (role in ('sysadmin', 'admin', 'center_head', 'nurse'));

update nurses set role = 'sysadmin' where role = 'admin' and institution_id is null;

alter table nurses add column if not exists phone                text;
alter table nurses add column if not exists must_change_password boolean not null default false;

alter table institutions add column if not exists address text;
alter table institutions add column if not exists phone   text;
