-- =====================================================================
-- V-Copilot (방문간호 음성 코파일럿) - Supabase 테이블 생성 스크립트
-- 근거: 개발 지침서 4장(별지 제14호서식 데이터 모델), 6장(저장/이메일)
-- 실행: Supabase 대시보드 > SQL Editor 에 전체 붙여넣고 Run
-- =====================================================================

-- 확장: UUID 생성
create extension if not exists "pgcrypto";

-- ---------------------------------------------------------------------
-- 1. institutions (장기요양기관) — [확정] 4-1 공통헤더 기준
-- ---------------------------------------------------------------------
create table if not exists institutions (
    id                  uuid primary key default gen_random_uuid(),
    name                text not null,                 -- 장기요양기관명
    institution_code    text unique,                    -- 장기요양기관기호
    manager_name        text,                            -- 관리책임자(관리자) 이름
    manager_email       text,                            -- 관리자 이메일 (발송 수신자 기본값)
    created_at          timestamptz not null default now()
);

comment on table institutions is '장기요양기관 — [확정] 4-1 공통 헤더';

-- ---------------------------------------------------------------------
-- 2. nurses (방문간호사) — [확인 필요] 정식 인증 전 임시 계정 테이블
--    로그인/인증 방식은 미정이므로 이번 MVP는 이름 선택 방식의 stub.
-- ---------------------------------------------------------------------
create table if not exists nurses (
    id                  uuid primary key default gen_random_uuid(),
    institution_id      uuid references institutions(id) on delete set null,
    name                text not null,
    email               text,
    license_no          text,                            -- 간호사 면허번호(선택)
    created_at          timestamptz not null default now()
);

comment on table nurses is '방문간호사 — [확인 필요] 정식 로그인/인증 전 임시 구조';

-- ---------------------------------------------------------------------
-- 3. care_recipients (수급자) — [확정] 4-1 공통헤더 기준
-- ---------------------------------------------------------------------
create table if not exists care_recipients (
    id                          uuid primary key default gen_random_uuid(),
    institution_id              uuid references institutions(id) on delete set null,
    name                        text not null,                -- 수급자 성명
    birth_date                  date,                          -- 생년월일
    ltci_grade                  text,                          -- 장기요양등급
    ltci_number                 text,                          -- 장기요양인정번호
    doctor_order_hospital       text,                          -- 방문간호지시서-의료기관명칭
    doctor_order_issue_date     date,                          -- 방문간호지시서-발급일
    doctor_order_valid_until    date,                          -- 방문간호지시서-유효기간
    doctor_order_license_no     text,                          -- 방문간호지시서-의사면허번호
    visits_per_week             int,                           -- 방문횟수(주 O회)
    created_at                  timestamptz not null default now(),
    updated_at                  timestamptz not null default now()
);

comment on table care_recipients is '수급자(대상자) — [확정] 4-1 공통 헤더';

-- ---------------------------------------------------------------------
-- 4. visit_records (방문 기록 = 별지 제14호 1건)
--    [확인 필요] 원본 서식은 1장에 최대 3회 방문 반복 기재 가능하나,
--    MVP는 "1방문 = 1건 저장" 구조로 단순화 (AI 제안, 4장 참고).
--    visit_group_id 는 추후 3건을 묶어 PDF 1장으로 합칠 때 사용할 수 있는
--    확장 필드로 미리 마련해둠(지금은 사용하지 않아도 됨).
-- ---------------------------------------------------------------------
create table if not exists visit_records (
    id                  uuid primary key default gen_random_uuid(),
    care_recipient_id   uuid not null references care_recipients(id) on delete cascade,
    nurse_id            uuid references nurses(id) on delete set null,
    institution_id      uuid references institutions(id) on delete set null,

    visit_group_id      uuid,                            -- [확장용] 3회 통합 서식 그룹핑 (미사용 가능)
    visit_date          date not null,
    start_time          time,
    end_time            time,
    total_minutes       int,                             -- 총 방문시간(분)

    -- 기본(바이탈)
    bp_systolic         int,                             -- 혈압 수축기
    bp_diastolic        int,                             -- 혈압 이완기
    pulse               int,                             -- 맥박(회/분)
    respiration         int,                             -- 호흡(회/분)
    temperature         numeric(4,1),                    -- 체온(°C)

    -- 건강관리 / 간호관리 — 체크박스 + 세부내용을 JSON 배열로 저장
    -- 예: [{"item": "욕창관리", "checked": true, "minutes": 10, "detail": "..."}]
    health_management   jsonb not null default '[]'::jsonb,   -- 관절오그라듦예방/투약관리/기초건강관리/인지훈련
    nursing_management  jsonb not null default '[]'::jsonb,   -- 욕창관리/영양관리/통증관리/배설관리/당뇨발관리/호흡기간호/투석간호/구강간호

    special_notes       text,                            -- 특이사항(자유 텍스트)

    -- 서명 (기능①에서는 전자서명 이미지 대신 "서명완료" 텍스트/플래그로 단순화)
    nurse_signed        boolean not null default false,
    nurse_signed_at      timestamptz,
    recipient_signed     boolean not null default false,
    recipient_signed_by  text,                            -- 대리 서명 시 성명
    recipient_sign_note  text,                            -- 대리 서명 사유 등

    -- AI 처리 메타데이터
    raw_transcript       text,                            -- STT 원문
    ai_mapped_json        jsonb,                          -- GPT 매핑 원본 결과(감사/디버그용)
    ai_confidence          numeric(5,2),                  -- 전체 AI 일치율(%)

    -- 상태 관리 — [AI 제안] 6장
    status               text not null default 'draft'
                         check (status in ('draft','signed','sent')),

    file_name            text,                            -- "YYYYMMDD_수급자명.pdf" 등
    pdf_path             text,                            -- Supabase Storage 경로 또는 로컬 경로

    created_at           timestamptz not null default now(),
    updated_at           timestamptz not null default now()
);

comment on table visit_records is '방문 기록 1건 = 별지 제14호 서식 1건 (MVP: 1방문=1건)';

create index if not exists idx_visit_records_recipient on visit_records(care_recipient_id);
create index if not exists idx_visit_records_nurse on visit_records(nurse_id);
create index if not exists idx_visit_records_date on visit_records(visit_date);
create index if not exists idx_visit_records_status on visit_records(status);

-- ---------------------------------------------------------------------
-- 5. visit_field_edits (AI 채움값 vs 간호사 수정값 이력)
--    [AI 제안] 3-3: "AI가 채운 필드"와 "간호사가 수정한 필드"를 구분 표시,
--    정확도 개선·책임 소재 확인에 활용
-- ---------------------------------------------------------------------
create table if not exists visit_field_edits (
    id                  uuid primary key default gen_random_uuid(),
    visit_record_id     uuid not null references visit_records(id) on delete cascade,
    field_name          text not null,                   -- 예: 'bp_systolic', 'special_notes'
    ai_value             text,                            -- AI가 채운 원래 값(문자열화)
    nurse_value          text,                            -- 간호사가 최종 수정한 값
    edited_by            text,                            -- 'ai' | 'nurse'
    edited_at             timestamptz not null default now()
);

comment on table visit_field_edits is 'AI 자동채움 대비 간호사 직접수정 이력 — 책임소재/정확도 개선용';

create index if not exists idx_field_edits_visit on visit_field_edits(visit_record_id);

-- ---------------------------------------------------------------------
-- 6. email_logs (이메일 발송 이력) — [AI 제안] 6장
-- ---------------------------------------------------------------------
create table if not exists email_logs (
    id                  uuid primary key default gen_random_uuid(),
    visit_record_id     uuid not null references visit_records(id) on delete cascade,
    sent_to              text not null,
    sent_by_nurse_id     uuid references nurses(id) on delete set null,
    subject               text,
    status                text not null check (status in ('success','failed')),
    error_message         text,
    sent_at               timestamptz not null default now()
);

comment on table email_logs is '관리자 이메일 발송 이력 — 발송실패/누락 추적용';

create index if not exists idx_email_logs_visit on email_logs(visit_record_id);

-- ---------------------------------------------------------------------
-- 7. terminology_dictionary (방문간호 의료 용어 사전)
--    [AI 제안] 5-2: 부정확 인식 시 후보 제시용 도메인 용어 사전
--    (GPT 매 호출 대신 서버 사전 + 편집거리/유사도 매칭)
-- ---------------------------------------------------------------------
create table if not exists terminology_dictionary (
    id                  uuid primary key default gen_random_uuid(),
    term                 text not null,                   -- 정식 용어명 (예: 'L-tube(비위관)')
    category              text,                            -- 예: '치료적처치', '간호관리'
    aliases               jsonb not null default '[]'::jsonb,  -- 발음/오인식 유사표현 배열
    created_at             timestamptz not null default now()
);

comment on table terminology_dictionary is '방문간호 도메인 용어 사전 — 음성 오인식 후보 매칭용';

create unique index if not exists idx_terminology_term on terminology_dictionary(term);

-- =====================================================================
-- updated_at 자동 갱신 트리거 (선택)
-- =====================================================================
create or replace function set_updated_at()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

drop trigger if exists trg_care_recipients_updated on care_recipients;
create trigger trg_care_recipients_updated
before update on care_recipients
for each row execute function set_updated_at();

drop trigger if exists trg_visit_records_updated on visit_records;
create trigger trg_visit_records_updated
before update on visit_records
for each row execute function set_updated_at();

-- =====================================================================
-- 로그인 계정/역할 + 관리자 기록지 확인 필드는 아래 마이그레이션에 있습니다.
-- 새로 설치할 때도 이 파일 실행 후 db/migrations/002_auth_roles.sql 을 이어서 실행하세요.
-- =====================================================================

-- =====================================================================
-- 참고: RLS(Row Level Security)
-- 이번 MVP는 서버(Streamlit 백엔드)에서 service_role 키로 접근하는
-- 내부용 앱이므로 RLS를 기본 비활성 상태로 둡니다.
-- 외부에 공개 배포하거나 간호사가 브라우저에서 anon key로 직접 접근하는
-- 구조로 바꿀 경우, 아래처럼 RLS를 켜고 institution_id 기준 정책을
-- 반드시 추가해야 합니다. (DEV.md '보안' 섹션 참고)
--
-- alter table visit_records enable row level security;
-- =====================================================================
