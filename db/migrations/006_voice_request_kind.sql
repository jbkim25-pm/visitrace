-- =====================================================================
-- V-Copilot 마이그레이션 006 — 음성기록 신청에 '텍스트 변환 신청' 추가
-- 실행: Supabase 대시보드 > SQL Editor 에 전체 붙여넣고 Run (여러 번 실행해도 안전)
--
-- 텍스트 변환(개인정보 *** 가림)은 시스템관리자만 한다. 간호사·센터장은 신청하고,
-- 시스템관리자가 변환한 녹취록 파일을 전달한 뒤 처리 완료로 바꾼다.
-- 기존 신청은 모두 다운로드 신청(kind = 'download')으로 남는다.
-- =====================================================================

alter table voice_download_requests
    add column if not exists kind text not null default 'download';

do $$ begin
    alter table voice_download_requests
        add constraint voice_download_requests_kind_check check (kind in ('download', 'transcript'));
exception when duplicate_object then null; end $$;

comment on column voice_download_requests.kind is 'download(다운로드 신청) / transcript(텍스트 변환 신청)';

-- 같은 파일·같은 사람·같은 종류의 신청은 하나만 대기시킨다.
drop index if exists idx_voice_req_one_pending;
create unique index if not exists idx_voice_req_one_pending_kind
    on voice_download_requests(drive_file_id, requested_by, kind) where status = 'pending';
