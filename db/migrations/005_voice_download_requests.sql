-- =====================================================================
-- V-Copilot 마이그레이션 005 — 음성기록(블랙박스) 다운로드 신청
-- 실행: Supabase 대시보드 > SQL Editor 에 전체 붙여넣고 Run (여러 번 실행해도 안전)
--
-- 녹음 파일과 그 정보(센터/간호사/환자/시각)는 구글 드라이브에 저장하고,
-- DB에는 누가 어떤 파일의 다운로드를 신청했고 누가 처리했는지만 남긴다.
-- 기존 테이블은 바꾸지 않는다.
-- =====================================================================

create table if not exists voice_download_requests (
    id              uuid primary key default gen_random_uuid(),
    drive_file_id   text not null,                  -- 구글 드라이브 파일 id
    file_name       text not null,
    institution_id  uuid references institutions(id) on delete set null,
    requested_by    uuid not null references nurses(id) on delete cascade,
    status          text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
    decided_by      uuid references nurses(id) on delete set null,
    decided_at      timestamptz,
    created_at      timestamptz not null default now()
);

comment on table voice_download_requests is '음성기록 다운로드 신청 — 센터장이 신청하고 시스템관리자가 내려받아 전달한다';

-- status: pending(신청 중) / approved(처리 완료) / rejected(반려)
create index if not exists idx_voice_req_requester on voice_download_requests(requested_by, created_at desc);
create index if not exists idx_voice_req_status on voice_download_requests(status, created_at desc);
-- 같은 파일을 같은 사람이 중복으로 대기시키지 못하게 한다.
create unique index if not exists idx_voice_req_one_pending
    on voice_download_requests(drive_file_id, requested_by) where status = 'pending';

-- 앱 서버(service_role)만 접근한다.
alter table voice_download_requests enable row level security;
