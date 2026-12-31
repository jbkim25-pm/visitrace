-- =====================================================================
-- V-Copilot 마이그레이션 004 — 간호일정 + '관리자' 역할 정리
-- 실행: Supabase 대시보드 > SQL Editor 에 전체 붙여넣고 Run (여러 번 실행해도 안전)
--
-- 1) 로그인 구분에서 '관리자(admin)' 를 없앴다(방문간호사 / 센터장 / 시스템관리자).
--    남아 있는 admin 계정은 소속 센터가 있으면 센터장, 없으면 시스템관리자로 바꾼다.
--
-- 2) nurse_schedules: 간호사별 방문 일정
--    - 방문간호사는 자기 일정만, 센터장은 자기 센터 간호사 일정 전체, 시스템관리자는 전체를 관리(앱에서 처리)
--    - alarm_minutes: 시작 몇 분 전부터 알림을 띄울지(null = 알림 없음).
--      로그인할 때 알림 시간이 된 오늘 일정을 팝업으로 보여준다.
-- =====================================================================

update nurses set role = 'center_head' where role = 'admin' and institution_id is not null;
update nurses set role = 'sysadmin'    where role = 'admin' and institution_id is null;

create table if not exists nurse_schedules (
    id                  uuid primary key default gen_random_uuid(),
    institution_id      uuid references institutions(id) on delete cascade,
    nurse_id            uuid not null references nurses(id) on delete cascade,
    care_recipient_id   uuid references care_recipients(id) on delete set null,
    title               text not null,                  -- 예: '정기 방문', '드레싱 교체'
    start_at            timestamptz not null,
    end_at              timestamptz,
    location            text,                           -- 방문 주소 등
    memo                text,
    alarm_minutes       int,                            -- null = 알림 없음, 0 = 시작 시각
    created_by          uuid references nurses(id) on delete set null,
    created_at          timestamptz not null default now(),
    updated_at          timestamptz not null default now()
);

comment on table nurse_schedules is '간호일정 — 간호사별 방문 일정과 로그인 알림';

create index if not exists idx_schedules_nurse_start on nurse_schedules(nurse_id, start_at);
create index if not exists idx_schedules_institution_start on nurse_schedules(institution_id, start_at);

drop trigger if exists trg_nurse_schedules_updated on nurse_schedules;
create trigger trg_nurse_schedules_updated
before update on nurse_schedules
for each row execute function set_updated_at();
