/**
 * MX-5 ND2 차계부 — Supabase & 보안 설정 파일
 *
 * 1. Supabase 프로젝트 생성 후 Project Settings > API 에서
 *    Project URL 과 anon public key 를 아래에 입력하세요.
 * 2. DEFAULT_PIN: 타인의 무단 수정을 막기 위한 기본 4자리 PIN입니다.
 *    (앱 내 [⚙️ 앱 설정 > 보안 PIN]에서 변경 가능하며, 최초 1회 인증 후 기기에 기억됩니다.)
 */
window.MX5_CONFIG = {
  SUPABASE_URL: "https://fhcnksrkqordqpcerhiq.supabase.co",
  SUPABASE_ANON_KEY: "sb_publishable_Ioxs5zdk8MFfI9UHey8zDA_qGcUf3hZ",
  DEFAULT_PIN: "1025",
};
