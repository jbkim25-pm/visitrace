export interface CareItem { item: string; checked: boolean; minutes: number | null; detail: string | null }
export interface Recipient {
  id: string; institution_id: string; name: string; birth_date: string | null; ltci_grade: string | null; ltci_number: string | null;
  doctor_order_hospital: string | null; doctor_order_issue_date: string | null; doctor_order_valid_until: string | null;
  doctor_order_license_no: string | null; visits_per_week: number | null;
}
export interface VisitForm {
  bp_systolic: number | null; bp_diastolic: number | null; pulse: number | null; respiration: number | null; temperature: number | null;
  health_management: CareItem[]; nursing_management: CareItem[]; special_notes: string | null;
  nurse_signed: boolean; recipient_signed: boolean; recipient_signed_by: string | null; recipient_sign_note: string | null; file_name: string | null;
}
export type Status = "draft" | "signed" | "sent";
export interface Visit extends VisitForm {
  id: string; visit_date: string; start_time: string | null; end_time: string | null; total_minutes: number | null; status: Status;
  ai_confidence: number | null; raw_transcript: string | null; admin_reviewed: boolean; admin_comment: string | null; nurse_id: string;
}
export interface VisitDetail {
  visit: Visit; recipient: Recipient; nurse: { id: string; name: string }; institution: { id: string; name: string }; editable: boolean;
  send_to: string; default_file_name: string; uncertain: { term: string; candidates: string[] }[];
}
export interface VisitRow {
  id: string; visit_date: string; start_time: string | null; end_time: string | null; total_minutes: number | null; status: Status;
  ai_confidence: number | null; admin_reviewed: boolean; admin_comment: string | null; nurse_id: string; recipient_name: string; nurse_name: string;
}
export interface Nurse {
  id: string; name: string; role: string; institution_id: string | null; login_id: string | null; email: string | null; is_active: boolean; last_login_at: string | null;
}
export interface Schedule {
  id: string; nurse_id: string; care_recipient_id: string | null; title: string; start_at: string; end_at: string | null; location: string | null;
  memo: string | null; alarm_minutes: number | null; nurse_name: string; recipient_name: string | null; due?: boolean;
}
export interface VoiceRow {
  id: string; name: string; mime: string; size: number; recorded_at: string; date: string; duration: number; institution_id: string; institution_name: string;
  nurse_id: string; nurse_name: string; recipient_name: string; download_request: string | null; transcript_request: string | null;
}
export interface VoiceRequest {
  id: string; drive_file_id: string; file_name: string; kind: "download" | "transcript"; status: "pending" | "approved" | "rejected"; created_at: string;
  institution_name: string; requester_name: string; requester_role: string; decided_name: string;
}
export const STATUS: Record<Status, string> = { draft: "작성중", signed: "서명완료", sent: "발송완료" };
export const ROLES = { nurse: "방문간호사", center_head: "센터장", sysadmin: "시스템관리자" } as const;
export const REQUEST: Record<string, string> = { pending: "신청 중", approved: "처리 완료", rejected: "반려" };
export const KIND = { download: "다운로드", transcript: "텍스트 변환" } as const;
export const GRADES = ["1등급", "2등급", "3등급", "4등급", "5등급", "인지지원등급"];
export const ALARMS: [number | null, string][] = [[null, "알림 없음"], [0, "시작 시각"], [10, "10분 전"], [30, "30분 전"], [60, "1시간 전"], [1440, "하루 전"]];
