/**
 * MX-5 ND2 차계부 — Supabase Backend Adapter (CarLogDB)
 * index.html 의 fetch("/api/...") 호출을 Supabase PostgreSQL 로 라우팅합니다.
 * 의존성: @supabase/supabase-js (v2 CDN), config.js (window.MX5_CONFIG)
 */
(function (global) {
  "use strict";

  // 용인 서킷 + 1분 짐카나 기준 소모품 기본 수명
  const CONSUMABLES_DEFAULTS = [
    {
      item_name: "엔진 오일",
      spec: "5W-30 합성유 (메탈로센 5W-30 GT / 지크 레이싱)",
      lifespan_months_short: 6, lifespan_km_short: 6000,
      lifespan_months_long: 12, lifespan_km_long: 12000,
      lifespan_circuit: 35, lifespan_gymkhana: 80,
      sort_order: 0,
    },
    {
      item_name: "브레이크액",
      spec: "모듈 RBF 600 / Racing DOT-4",
      lifespan_months_short: 12, lifespan_km_short: 30000,
      lifespan_months_long: 24, lifespan_km_long: 30000,
      lifespan_circuit: 40, lifespan_gymkhana: 120,
      sort_order: 1,
    },
    {
      item_name: "수동 미션 오일",
      spec: "레드라인 MT-85 (75W-85) MTF",
      lifespan_months_short: 36, lifespan_km_short: 40000,
      lifespan_months_long: 36, lifespan_km_long: 60000,
      lifespan_circuit: 65, lifespan_gymkhana: 200,
      sort_order: 2,
    },
    {
      item_name: "디퍼런셜 오일",
      spec: "모듈 기어 300 75W-90 LSD (0.6L)",
      lifespan_months_short: 36, lifespan_km_short: 40000,
      lifespan_months_long: 36, lifespan_km_long: 50000,
      lifespan_circuit: 40, lifespan_gymkhana: 90,
      sort_order: 3,
    },
    {
      item_name: "점화 플러그",
      spec: "NGK 루테늄 HX / R2558E-8",
      lifespan_months_short: 0, lifespan_km_short: 50000,
      lifespan_months_long: 0, lifespan_km_long: 60000,
      lifespan_circuit: 130, lifespan_gymkhana: 280,
      sort_order: 4,
    },
    {
      item_name: "구동 벨트 세트",
      spec: "마즈다 오리지널 순정품",
      lifespan_months_short: 60, lifespan_km_short: 90000,
      lifespan_months_long: 60, lifespan_km_long: 90000,
      lifespan_circuit: 0, lifespan_gymkhana: 0,
      sort_order: 5,
    },
    {
      item_name: "엔진 냉각수",
      spec: "Mazda Genuine FL22 (장기 주기)",
      lifespan_months_short: 36, lifespan_km_short: 60000,
      lifespan_months_long: 48, lifespan_km_long: 60000,
      lifespan_circuit: 0, lifespan_gymkhana: 0,
      sort_order: 6,
    },
    {
      item_name: "서모스탯",
      spec: "마즈다 오리지널 순정품",
      lifespan_months_short: 60, lifespan_km_short: 90000,
      lifespan_months_long: 60, lifespan_km_long: 90000,
      lifespan_circuit: 0, lifespan_gymkhana: 0,
      sort_order: 7,
    },
    {
      item_name: "에어컨 필터",
      spec: "포터2 사이즈 (149x143x15, 6개월 주기)",
      lifespan_months_short: 6, lifespan_km_short: 0,
      lifespan_months_long: 6, lifespan_km_long: 0,
      lifespan_circuit: 0, lifespan_gymkhana: 0,
      sort_order: 8,
    },
    {
      item_name: "엔진 마운트",
      spec: "마즈다 오리지널 순정품",
      lifespan_months_short: 72, lifespan_km_short: 100000,
      lifespan_months_long: 72, lifespan_km_long: 100000,
      lifespan_circuit: 0, lifespan_gymkhana: 0,
      sort_order: 9,
    },
    {
      item_name: "와이퍼",
      spec: "—",
      lifespan_months_short: 0, lifespan_km_short: 0,
      lifespan_months_long: 0, lifespan_km_long: 0,
      lifespan_circuit: 0, lifespan_gymkhana: 0,
      sort_order: 10,
    },
  ];

  const ALL_TABLES = [
    "fueling",
    "maintenance",
    "track_sessions",
    "drive_logs",
    "insurance",
    "vehicle_tax",
    "odometer_updates",
    "consumables_config",
    "consumables",
    "route_archive",
    "settings",
    "app_settings",
  ];

  let _client = null;
  let _seededOnce = false;

  function getClient() {
    if (_client) return _client;
    const cfg = global.MX5_CONFIG || {};
    const url = (cfg.SUPABASE_URL || "").trim();
    const key = (cfg.SUPABASE_ANON_KEY || "").trim();
    if (!url || !key || url.includes("YOUR_PROJECT_ID") || key.includes("YOUR_SUPABASE_ANON_KEY")) {
      throw new Error("config.js 에 SUPABASE_URL 과 SUPABASE_ANON_KEY 를 설정해 주세요.");
    }
    if (!global.supabase || typeof global.supabase.createClient !== "function") {
      throw new Error("Supabase SDK(@supabase/supabase-js)가 로드되지 않았습니다.");
    }
    _client = global.supabase.createClient(url, key, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
    return _client;
  }

  function assertOk(res, context) {
    if (res.error) {
      console.error(`[Supabase Error: ${context}]`, res.error);
      throw new Error(res.error.message || `DB 오류 (${context})`);
    }
    return res.data;
  }

  function todayStr() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  function toIntOrNull(v) {
    if (v === null || v === undefined || v === "") return null;
    const n = parseInt(v, 10);
    return Number.isNaN(n) ? null : n;
  }

  function toInt(v, fallback = 0) {
    const n = parseInt(v, 10);
    return Number.isNaN(n) ? fallback : n;
  }

  function toFloat(v, fallback = 0) {
    const n = parseFloat(v);
    return Number.isNaN(n) ? fallback : n;
  }

  function isBrakeFluidItem(name) {
    return typeof name === "string" && name.includes("브레이크액");
  }

  function parseDateYMD(str) {
    if (!str || typeof str !== "string") return null;
    const m = str.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return null;
    const dt = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    return Number.isNaN(dt.getTime()) ? null : dt;
  }

  function formatDateYMD(dt) {
    const y = dt.getFullYear();
    const m = String(dt.getMonth() + 1).padStart(2, "0");
    const d = String(dt.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  function addDaysYMD(ymd, deltaDays) {
    const dt = parseDateYMD(ymd);
    if (!dt) return "";
    dt.setDate(dt.getDate() + deltaDays);
    return formatDateYMD(dt);
  }

  function addYearsYMD(ymd, deltaYears) {
    const dt = parseDateYMD(ymd);
    if (!dt) return "";
    dt.setFullYear(dt.getFullYear() + deltaYears);
    return formatDateYMD(dt);
  }

  // SHA-256 해시 (Web Crypto 지원 시 사용, 비보안 컨텍스트용 폴백 포함)
  async function hashPin(pin) {
    const text = "mx5-nd2-pin::" + String(pin || "");
    if (global.crypto && global.crypto.subtle && typeof TextEncoder !== "undefined") {
      const buf = await global.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
      return Array.from(new Uint8Array(buf))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
    }
    // Lightweight fallback hash for non-HTTPS local testing
    let h = 2166136261;
    for (let i = 0; i < text.length; i++) {
      h ^= text.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return "fnv_" + (h >>> 0).toString(16).padStart(8, "0");
  }

  // 이미지 파일을 용량 최적화 Data URL로 변환 (별도 Storage 버킷 설정 없이 즉시 동작)
  function fileToDataUrl(file, maxDim = 1280, quality = 0.82) {
    return new Promise((resolve, reject) => {
      if (!file) return resolve("");
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("이미지 파일을 읽지 못했습니다."));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => resolve(reader.result); // HEIC 등 캔버스 미지원 시 원본 폴백
        img.onload = () => {
          try {
            let { width, height } = img;
            if (width > maxDim || height > maxDim) {
              if (width >= height) {
                height = Math.round((height * maxDim) / width);
                width = maxDim;
              } else {
                width = Math.round((width * maxDim) / height);
                height = maxDim;
              }
            }
            const canvas = document.createElement("canvas");
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(img, 0, 0, width, height);
            resolve(canvas.toDataURL("image/jpeg", quality));
          } catch {
            resolve(reader.result);
          }
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  // 기본 시드 확인 (최초 빈 DB인 경우에만 시드)
  async function ensureSeeded() {
    if (_seededOnce) return;
    const sb = getClient();
    const { data, error } = await sb.from("consumables_config").select("id").limit(1);
    if (error) throw new Error(error.message);
    if (!data || data.length === 0) {
      await sb.from("consumables_config").upsert(
        CONSUMABLES_DEFAULTS.map((d) => ({ ...d, is_custom: 0, purchase_url: "", detailed_memo: "" })),
        { onConflict: "item_name", ignoreDuplicates: true }
      );
      await sb.from("consumables").upsert(
        CONSUMABLES_DEFAULTS.map((d) => ({ item_name: d.item_name })),
        { onConflict: "item_name", ignoreDuplicates: true }
      );
      await sb.from("settings").upsert({ key: "driving_env", value: "short" }, { onConflict: "key", ignoreDuplicates: true });
    }
    _seededOnce = true;
  }

  // 전체 테이블 스냅샷을 병렬로 조회 (네트워크 왕복 최소화)
  async function fetchSnapshot(tableNames) {
    const sb = getClient();
    const entries = await Promise.all(
      tableNames.map(async (t) => {
        const res = await sb.from(t).select("*");
        return [t, assertOk(res, `select ${t}`) || []];
      })
    );
    return Object.fromEntries(entries);
  }

  // ── 도메인 계산 헬퍼 (app.py 로직과 100% 동일 + 브레이크액 블리딩 확장) ──

  function calcCurrentOdometer(snap) {
    let maxOdo = 0;
    for (const tbl of ["fueling", "maintenance", "track_sessions", "drive_logs", "odometer_updates"]) {
      for (const r of snap[tbl] || []) {
        const v = toInt(r.odometer, 0);
        if (v > maxOdo) maxOdo = v;
      }
    }
    return maxOdo;
  }

  function calcTotalTrack(snap, sessionType, upToDate = null) {
    let sum = 0;
    for (const r of snap.track_sessions || []) {
      if (r.session_type !== sessionType) continue;
      if (upToDate && r.date && r.date > upToDate) continue;
      sum += toInt(r.count, 0);
    }
    return sum;
  }

  function getAppSettingMap(snap) {
    const m = {};
    for (const r of snap.app_settings || []) m[r.key] = r.value;
    return m;
  }

  function getDrivingEnvFromSnap(snap) {
    const row = (snap.settings || []).find((r) => r.key === "driving_env");
    return row ? row.value : "short";
  }

  function getLastReplacementInfo(itemName, snap) {
    const maintRows = (snap.maintenance || [])
      .filter((r) => r.item === itemName && r.date)
      .sort((a, b) => (b.date.localeCompare(a.date) || (b.id - a.id)));
    const maint = maintRows[0] || null;

    const con = (snap.consumables || []).find((r) => r.item_name === itemName) || null;
    const maintDate = maint && maint.date ? maint.date : null;
    const conDate = con && con.last_replaced_date ? con.last_replaced_date : null;

    if (maintDate && (!conDate || maintDate >= conDate)) {
      return {
        lastDate: maintDate,
        lastOdo: toInt(maint.odometer, 0),
        lastCircuit: calcTotalTrack(snap, "서킷 세션", maintDate),
        lastGym: calcTotalTrack(snap, "짐카나 런", maintDate),
        conRow: con,
      };
    }
    if (conDate) {
      return {
        lastDate: conDate,
        lastOdo: toInt(con.last_replaced_odometer, 0),
        lastCircuit: toInt(con.last_replaced_circuit_sessions, 0),
        lastGym: toInt(con.last_replaced_gymkhana_runs, 0),
        conRow: con,
      };
    }
    return { lastDate: null, lastOdo: 0, lastCircuit: 0, lastGym: 0, conRow: con };
  }

  function getFallbackStartDate(snap) {
    const appMap = getAppSettingMap(snap);
    if (appMap.vehicle_release_date && appMap.vehicle_release_date.trim()) {
      return appMap.vehicle_release_date.trim();
    }
    let minDate = null;
    for (const tbl of ["fueling", "odometer_updates"]) {
      for (const r of snap[tbl] || []) {
        if (r.date && (!minDate || r.date < minDate)) minDate = r.date;
      }
    }
    return minDate;
  }

  function calculateWearFromSnap(cfg, drivingEnv, snap, currentOdo, totalCircuit, totalGym) {
    const lm = toFloat(drivingEnv === "short" ? cfg.lifespan_months_short : cfg.lifespan_months_long, 0);
    const lk = toFloat(drivingEnv === "short" ? cfg.lifespan_km_short : cfg.lifespan_km_long, 0);
    const lc = toFloat(cfg.lifespan_circuit, 0);
    const lg = toFloat(cfg.lifespan_gymkhana, 0);

    const rep = getLastReplacementInfo(cfg.item_name, snap);
    const cycleRef = rep.lastDate || "INITIAL";
    const bleedDone = Boolean(rep.conRow && rep.conRow.last_bled_date && rep.conRow.last_bled_cycle_ref === cycleRef);
    const lastBledDate = bleedDone ? rep.conRow.last_bled_date : null;

    let baseDate = rep.lastDate;
    let baseOdo = rep.lastOdo;
    let baseCircuit = rep.lastCircuit;
    let baseGym = rep.lastGym;
    let isFallback = false;

    if (!baseDate) {
      baseDate = getFallbackStartDate(snap);
      isFallback = true;
      baseOdo = 0;
      baseCircuit = 0;
      baseGym = 0;
    }

    const lastDt = baseDate ? parseDateYMD(baseDate) : null;
    const days = lastDt ? Math.max(0, (Date.now() - lastDt.getTime()) / 86400000) : null;
    const dist = lastDt ? Math.max(0, currentOdo - baseOdo) : null;
    const circLaps = lastDt ? Math.max(0, totalCircuit - baseCircuit) : null;
    const gymRuns = lastDt ? Math.max(0, totalGym - baseGym) : null;

    const sinceLast = lastDt
      ? {
          days: Math.floor(days),
          distance: dist,
          circuit_laps: circLaps,
          gymkhana_runs: gymRuns,
          is_fallback: isFallback,
        }
      : null;

    if (lm <= 0 && lk <= 0 && lc <= 0 && lg <= 0) {
      return {
        wear: null,
        visual: true,
        lastReplaced: rep.lastDate ? { date: rep.lastDate, odometer: rep.lastOdo } : null,
        sinceLast: rep.lastDate ? sinceLast : null,
        bleedRecommended: false,
        bleedDone,
        lastBledDate,
        cycleRef,
      };
    }

    if (!lastDt) {
      return {
        wear: null,
        visual: false,
        lastReplaced: rep.lastDate ? { date: rep.lastDate, odometer: rep.lastOdo } : null,
        sinceLast: null,
        bleedRecommended: false,
        bleedDone,
        lastBledDate,
        cycleRef,
      };
    }

    const um = lm > 0 ? 100.0 / lm : 0;
    const uk = lk > 0 ? 100.0 / (lk / 1000.0) : 0;
    const uc = lc > 0 ? 100.0 / lc : 0;
    const ug = lg > 0 ? 100.0 / lg : 0;

    const tw = (days / 30.4) * um;
    const dw = (dist / 1000.0) * uk;
    const trw = circLaps * uc + gymRuns * ug;
    const wear = Math.round((Math.max(tw, dw) + trw) * 10) / 10;

    // 브레이크액 50% ~ 79.9% 구간: 캘리퍼 블리딩 권장 (블리딩 완료 체크 시 해제)
    const bleedRecommended = isBrakeFluidItem(cfg.item_name) && wear >= 50 && wear < 80 && !bleedDone;

    return {
      wear,
      visual: false,
      lastReplaced: rep.lastDate ? { date: rep.lastDate, odometer: rep.lastOdo } : null,
      sinceLast,
      bleedRecommended,
      bleedDone,
      lastBledDate,
      cycleRef,
    };
  }

  function calcFuelEconomy(fuelRows) {
    const rows = [...(fuelRows || [])].sort((a, b) => a.odometer - b.odometer || a.id - b.id);
    if (rows.length < 2) return null;
    const driven = rows[rows.length - 1].odometer - rows[0].odometer;
    const fuel = rows.slice(1).reduce((acc, r) => acc + toFloat(r.fuel_volume, 0), 0);
    if (fuel <= 0 || driven <= 0) return null;
    return Math.round((driven / fuel) * 100) / 100;
  }

  function calcTotalCost(snap) {
    let total = 0;
    for (const tbl of ["fueling", "maintenance", "track_sessions", "drive_logs", "insurance", "vehicle_tax"]) {
      for (const r of snap[tbl] || []) total += toInt(r.cost, 0);
    }
    return total;
  }

  // ── 공개 API (CarLogDB) ──

  const CarLogDB = {
    CONSUMABLES_DEFAULTS,
    hashPin,
    fileToDataUrl,

    async getDrivingEnv() {
      await ensureSeeded();
      const sb = getClient();
      const res = await sb.from("settings").select("value").eq("key", "driving_env").maybeSingle();
      const data = assertOk(res, "getDrivingEnv");
      return data ? data.value : "short";
    },

    async setDrivingEnv(env) {
      const val = env === "long" ? "long" : "short";
      const sb = getClient();
      const res = await sb.from("settings").upsert({ key: "driving_env", value: val }, { onConflict: "key" });
      assertOk(res, "setDrivingEnv");
      return val;
    },

    async getHomeData() {
      await ensureSeeded();
      const snap = await fetchSnapshot([
        "fueling",
        "maintenance",
        "track_sessions",
        "drive_logs",
        "insurance",
        "vehicle_tax",
        "odometer_updates",
        "consumables_config",
        "consumables",
        "settings",
        "app_settings",
      ]);

      const drivingEnv = getDrivingEnvFromSnap(snap);
      const currentOdo = calcCurrentOdometer(snap);
      const fuelEconomy = calcFuelEconomy(snap.fueling);
      const totalCost = calcTotalCost(snap);
      const appMap = getAppSettingMap(snap);
      const alertThreshold = toFloat(appMap.alert_threshold, 80);

      const isFirstRun = !["fueling", "maintenance", "track_sessions", "drive_logs", "insurance", "odometer_updates"].some(
        (t) => (snap[t] || []).length > 0
      );

      // 보험 만료 30일 전 알림
      let insuranceWarning = null;
      const insSortedByExp = [...(snap.insurance || [])]
        .filter((r) => r.expiration_date)
        .sort((a, b) => b.expiration_date.localeCompare(a.expiration_date));
      if (insSortedByExp[0]) {
        const expDt = parseDateYMD(insSortedByExp[0].expiration_date);
        if (expDt && (expDt.getTime() - Date.now()) / 86400000 <= 30) {
          insuranceWarning = insSortedByExp[0].expiration_date;
        }
      }

      // 자동차 종합검사 알림 (자동차관리법: 만료일 전 90일 ~ 만료일 후 31일)
      // 기본 만료일: 2027-02-17 (최초등록일 2021-02-18 기준 2년 주기)
      const inspExpiry = (appMap.inspection_expiry_date || "2027-02-17").trim();
      let inspectionWarning = null;
      const inspExpDt = parseDateYMD(inspExpiry);
      if (inspExpDt) {
        const winStartStr = addDaysYMD(inspExpiry, -90);
        const winEndStr = addDaysYMD(inspExpiry, 31);
        const winStartDt = parseDateYMD(winStartStr);
        const winEndDt = parseDateYMD(winEndStr);
        const nowDt = parseDateYMD(todayStr());
        if (winStartDt && winEndDt && nowDt && nowDt >= winStartDt) {
          const daysLeft = Math.round((winEndDt.getTime() - nowDt.getTime()) / 86400000);
          inspectionWarning = {
            expiry_date: inspExpiry,
            window_start: winStartStr,
            window_end: winEndStr,
            days_left: daysLeft,
            overdue: daysLeft < 0,
          };
        }
      }

      // 인수 후 주행거리
      const initialOdo = toIntOrNull(appMap.initial_odometer);
      const drivenSinceAcquisition = initialOdo !== null && currentOdo > initialOdo ? currentOdo - initialOdo : null;

      // 보험 갱신 후 주행거리
      let drivenSinceInsurance = null;
      const insSortedByRenew = [...(snap.insurance || [])]
        .filter((r) => r.renewal_date)
        .sort((a, b) => b.renewal_date.localeCompare(a.renewal_date) || b.id - a.id);
      if (insSortedByRenew[0]) {
        const insRec = insSortedByRenew[0];
        let odoAtIns = toIntOrNull(insRec.odometer);
        if (odoAtIns === null) {
          for (const tbl of ["fueling", "maintenance", "track_sessions", "drive_logs", "odometer_updates"]) {
            for (const r of snap[tbl] || []) {
              if (r.odometer != null && r.date && r.date <= insRec.renewal_date) {
                const v = toInt(r.odometer, 0);
                if (odoAtIns === null || v > odoAtIns) odoAtIns = v;
              }
            }
          }
        }
        if (odoAtIns !== null && currentOdo > odoAtIns) {
          drivenSinceInsurance = currentOdo - odoAtIns;
        }
      }

      // 최근 6회 구간 연비
      const frows = [...(snap.fueling || [])].sort((a, b) => a.odometer - b.odometer || a.id - b.id);
      const fuelTrend = [];
      for (let i = 1; i < frows.length; i++) {
        const dKm = frows[i].odometer - frows[i - 1].odometer;
        const fuel = toFloat(frows[i].fuel_volume, 0);
        if (fuel > 0 && dKm > 0) {
          fuelTrend.push({ label: frows[i].date, economy: Math.round((dKm / fuel) * 100) / 100 });
        }
      }
      const fuelTrendLast6 = fuelTrend.slice(-6);

      // 최근 6개월 월별 지출
      const now = new Date();
      const monthlyExpenditure = [];
      const costTables = [
        ["fueling", "date"],
        ["maintenance", "date"],
        ["track_sessions", "date"],
        ["drive_logs", "date"],
        ["insurance", "renewal_date"],
        ["vehicle_tax", "date"],
      ];
      for (let i = 5; i >= 0; i--) {
        const dt = new Date(now.getFullYear(), now.getMonth() - i, 1);
        const ms = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}`;
        let cost = 0;
        for (const [tbl, dcol] of costTables) {
          for (const r of snap[tbl] || []) {
            if (r[dcol] && String(r[dcol]).startsWith(ms)) cost += toInt(r.cost, 0);
          }
        }
        monthlyExpenditure.push({ month: ms, cost });
      }

      // 소모품 마모 알림 + 브레이크액 50~79% 캘리퍼 블리딩 권장 알림
      const totalCircuit = calcTotalTrack(snap, "서킷 세션");
      const totalGym = calcTotalTrack(snap, "짐카나 런");
      const warnings = [];
      const configs = [...(snap.consumables_config || [])].sort((a, b) => a.id - b.id);
      for (const cfg of configs) {
        const wInfo = calculateWearFromSnap(cfg, drivingEnv, snap, currentOdo, totalCircuit, totalGym);
        if (wInfo.wear === null) continue;

        if (isBrakeFluidItem(cfg.item_name) && wInfo.wear >= 50 && wInfo.wear < 80) {
          if (wInfo.bleedRecommended) {
            warnings.push({
              item: cfg.item_name,
              wear: wInfo.wear,
              critical: false,
              warning: false,
              safe: false,
              bleed_recommended: true,
            });
          }
          continue;
        }

        if (wInfo.wear >= alertThreshold) {
          warnings.push({
            item: cfg.item_name,
            wear: wInfo.wear,
            critical: wInfo.wear >= 100,
            warning: wInfo.wear >= 90 && wInfo.wear < 100,
            safe: wInfo.wear >= alertThreshold && wInfo.wear < 90,
            bleed_recommended: false,
          });
        }
      }
      warnings.sort((a, b) => b.wear - a.wear);

      // 최근 기록 5건
      const recent = [];
      for (const r of snap.fueling || []) {
        recent.push({ date: r.date, type: "주유", desc: `${r.fuel_volume}L 주유`, cost: r.cost || 0, created_at: r.created_at || "", row_id: r.id });
      }
      for (const r of snap.maintenance || []) {
        const isInsp = r.item === "자동차 종합검사";
        recent.push({ date: r.date, type: isInsp ? "종합검사" : "정비", desc: isInsp ? (r.notes || "자동차 종합검사") : r.item, cost: r.cost || 0, created_at: r.created_at || "", row_id: r.id });
      }
      for (const r of snap.track_sessions || []) {
        const desc = r.session_type === "서킷 세션" ? `${r.session_type} ${r.count} Laps` : `${r.session_type} ${r.count}회`;
        recent.push({ date: r.date, type: "트랙", desc, cost: r.cost || 0, created_at: r.created_at || "", row_id: r.id });
      }
      for (const r of snap.drive_logs || []) {
        recent.push({ date: r.date, type: "주행", desc: r.memo || `${r.distance || ""}km 주행`, cost: r.cost || 0, created_at: r.created_at || "", row_id: r.id });
      }
      for (const r of snap.insurance || []) {
        recent.push({ date: r.renewal_date, type: "보험", desc: "자동차 보험 갱신", cost: r.cost || 0, created_at: r.created_at || "", row_id: r.id });
      }
      for (const r of snap.vehicle_tax || []) {
        recent.push({ date: r.date, type: "자동차세", desc: r.notes || "자동차세", cost: r.cost || 0, created_at: r.created_at || "", row_id: r.id });
      }
      for (const r of snap.odometer_updates || []) {
        recent.push({ date: r.date, type: "주행거리갱신", desc: `${r.odometer}km 갱신`, cost: 0, created_at: r.created_at || "", row_id: r.id });
      }
      recent.sort((a, b) => {
        if (a.date !== b.date) return b.date.localeCompare(a.date);
        const ca = a.created_at || "0";
        const cb = b.created_at || "0";
        if (ca !== cb) return cb.localeCompare(ca);
        return b.row_id - a.row_id;
      });

      const costPerKm =
        drivenSinceAcquisition && drivenSinceAcquisition > 0 ? Math.round(totalCost / drivenSinceAcquisition) : null;

      return {
        current_odometer: currentOdo,
        fuel_economy: fuelEconomy,
        total_cost: totalCost,
        driving_env: drivingEnv,
        warnings,
        recent_logs: recent.slice(0, 5),
        is_first_run: isFirstRun,
        insurance_warning: insuranceWarning,
        inspection_warning: inspectionWarning,
        fuel_trend: fuelTrendLast6,
        monthly_expenditure: monthlyExpenditure,
        alert_threshold: alertThreshold,
        driven_since_acquisition: drivenSinceAcquisition,
        driven_since_insurance: drivenSinceInsurance,
        cost_per_km: costPerKm,
      };
    },

    async getConsumablesStatus() {
      await ensureSeeded();
      const snap = await fetchSnapshot([
        "fueling",
        "maintenance",
        "track_sessions",
        "drive_logs",
        "odometer_updates",
        "consumables_config",
        "consumables",
        "settings",
        "app_settings",
      ]);

      const drivingEnv = getDrivingEnvFromSnap(snap);
      const currentOdo = calcCurrentOdometer(snap);
      const totalCircuit = calcTotalTrack(snap, "서킷 세션");
      const totalGym = calcTotalTrack(snap, "짐카나 런");

      const configs = [...(snap.consumables_config || [])].sort(
        (a, b) => toInt(a.sort_order, 0) - toInt(b.sort_order, 0) || a.id - b.id
      );

      const consumables = configs.map((cfg) => {
        const wInfo = calculateWearFromSnap(cfg, drivingEnv, snap, currentOdo, totalCircuit, totalGym);
        return {
          name: cfg.item_name,
          spec: cfg.spec || "",
          wear: wInfo.wear,
          visual_inspection: wInfo.visual,
          last_replaced: wInfo.lastReplaced,
          since_last: wInfo.sinceLast,
          lifespan_months_short: cfg.lifespan_months_short || 0,
          lifespan_km_short: cfg.lifespan_km_short || 0,
          lifespan_months_long: cfg.lifespan_months_long || 0,
          lifespan_km_long: cfg.lifespan_km_long || 0,
          lifespan_circuit: cfg.lifespan_circuit || 0,
          lifespan_gymkhana: cfg.lifespan_gymkhana || 0,
          is_custom: cfg.is_custom || 0,
          purchase_url: cfg.purchase_url || "",
          detailed_memo: cfg.detailed_memo || "",
          is_brake_fluid: isBrakeFluidItem(cfg.item_name),
          bleed_recommended: wInfo.bleedRecommended,
          bleed_done: wInfo.bleedDone,
          last_bled_date: wInfo.lastBledDate,
        };
      });

      return { driving_env: drivingEnv, consumables };
    },

    async addConsumable(data) {
      const name = (data.item_name || "").trim();
      if (!name) throw new Error("소모품 이름은 필수입니다.");
      const sb = getClient();
      const res = await sb.from("consumables_config").insert({
        item_name: name,
        spec: data.spec || "",
        lifespan_months_short: toFloat(data.lifespan_months_short, 0),
        lifespan_km_short: toFloat(data.lifespan_km_short, 0),
        lifespan_months_long: toFloat(data.lifespan_months_long, 0),
        lifespan_km_long: toFloat(data.lifespan_km_long, 0),
        lifespan_circuit: toFloat(data.lifespan_circuit, 0),
        lifespan_gymkhana: toFloat(data.lifespan_gymkhana, 0),
        is_custom: 1,
        purchase_url: data.purchase_url || "",
        detailed_memo: data.detailed_memo || "",
      });
      if (res.error) {
        if (res.error.code === "23505") throw new Error("이미 존재하는 소모품 이름입니다.");
        throw new Error(res.error.message);
      }
      await sb.from("consumables").upsert({ item_name: name }, { onConflict: "item_name", ignoreDuplicates: true });
    },

    async editConsumable(data) {
      const name = (data.item_name || "").trim();
      if (!name) throw new Error("소모품 이름은 필수입니다.");
      const sb = getClient();
      const res = await sb
        .from("consumables_config")
        .update({
          spec: data.spec || "",
          lifespan_months_short: toFloat(data.lifespan_months_short, 0),
          lifespan_km_short: toFloat(data.lifespan_km_short, 0),
          lifespan_months_long: toFloat(data.lifespan_months_long, 0),
          lifespan_km_long: toFloat(data.lifespan_km_long, 0),
          lifespan_circuit: toFloat(data.lifespan_circuit, 0),
          lifespan_gymkhana: toFloat(data.lifespan_gymkhana, 0),
          purchase_url: data.purchase_url || "",
          detailed_memo: data.detailed_memo || "",
        })
        .eq("item_name", name);
      assertOk(res, "editConsumable");
    },

    async deleteConsumable(name) {
      const item = (name || "").trim();
      if (!item) throw new Error("소모품 이름은 필수입니다.");
      const sb = getClient();
      assertOk(await sb.from("maintenance").delete().eq("item", item), "delete maintenance");
      assertOk(await sb.from("consumables").delete().eq("item_name", item), "delete consumables");
      assertOk(await sb.from("consumables_config").delete().eq("item_name", item), "delete consumables_config");
    },

    async resetConsumable(name) {
      const sb = getClient();
      const snap = await fetchSnapshot(["fueling", "maintenance", "track_sessions", "drive_logs", "odometer_updates"]);
      const today = todayStr();
      const curOdo = calcCurrentOdometer(snap);
      const totCircuit = calcTotalTrack(snap, "서킷 세션");
      const totGym = calcTotalTrack(snap, "짐카나 런");
      const res = await sb.from("consumables").upsert(
        {
          item_name: name,
          last_replaced_date: today,
          last_replaced_odometer: curOdo,
          last_replaced_circuit_sessions: totCircuit,
          last_replaced_gymkhana_runs: totGym,
          last_bled_date: null,
          last_bled_cycle_ref: null,
        },
        { onConflict: "item_name" }
      );
      assertOk(res, "resetConsumable");
      return { date: today, odometer: curOdo };
    },

    async markBrakeBleed(name, undo = false) {
      const itemName = (name || "브레이크액").trim();
      const sb = getClient();
      const snap = await fetchSnapshot(["maintenance", "consumables", "track_sessions"]);
      const rep = getLastReplacementInfo(itemName, snap);
      const cycleRef = rep.lastDate || "INITIAL";
      const today = todayStr();

      const payload = {
        item_name: itemName,
        last_bled_date: undo ? null : today,
        last_bled_cycle_ref: undo ? null : cycleRef,
      };
      // 기존 수동 리셋 정보 보존
      if (rep.conRow) {
        payload.last_replaced_date = rep.conRow.last_replaced_date;
        payload.last_replaced_odometer = rep.conRow.last_replaced_odometer || 0;
        payload.last_replaced_circuit_sessions = rep.conRow.last_replaced_circuit_sessions || 0;
        payload.last_replaced_gymkhana_runs = rep.conRow.last_replaced_gymkhana_runs || 0;
      }

      const res = await sb.from("consumables").upsert(payload, { onConflict: "item_name" });
      assertOk(res, "markBrakeBleed");
      return {
        item_name: itemName,
        bleed_done: !undo,
        last_bled_date: undo ? null : today,
        message: undo ? `${itemName} 블리딩 체크가 해제되었습니다.` : `${itemName} 캘리퍼 블리딩 완료 처리되었습니다.`,
      };
    },

    async getConsumableHistory(itemName) {
      const name = (itemName || "").trim();
      if (!name) throw new Error("item_name required");
      const snap = await fetchSnapshot([
        "consumables_config",
        "consumables",
        "maintenance",
        "track_sessions",
        "fueling",
        "odometer_updates",
        "settings",
        "app_settings",
      ]);

      const cfg = (snap.consumables_config || []).find((r) => r.item_name === name);
      if (!cfg) throw new Error("소모품을 찾을 수 없습니다.");

      const drivingEnv = getDrivingEnvFromSnap(snap);
      const lm = toFloat(drivingEnv === "short" ? cfg.lifespan_months_short : cfg.lifespan_months_long, 0);
      const lk = toFloat(drivingEnv === "short" ? cfg.lifespan_km_short : cfg.lifespan_km_long, 0);
      const lc = toFloat(cfg.lifespan_circuit, 0);
      const lg = toFloat(cfg.lifespan_gymkhana, 0);
      const hasLifespan = lm > 0 || lk > 0 || lc > 0 || lg > 0;

      const events = (snap.maintenance || [])
        .filter((r) => r.item === name)
        .sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id)
        .map((r) => ({ date: r.date, odometer: toInt(r.odometer, 0), kind: "정비" }));

      const con = (snap.consumables || []).find((r) => r.item_name === name);
      if (con && con.last_replaced_date) {
        const dates = new Set(events.map((e) => e.date));
        if (!dates.has(con.last_replaced_date)) {
          events.push({
            date: con.last_replaced_date,
            odometer: toInt(con.last_replaced_odometer, 0),
            kind: "수동 리셋",
          });
          events.sort((a, b) => a.date.localeCompare(b.date));
        }
      }

      let prevDate = getFallbackStartDate(snap);
      let prevOdo = 0;
      const history = [];

      for (const ev of events) {
        let wearPct = null;
        if (hasLifespan && prevDate) {
          const prevDt = parseDateYMD(prevDate);
          const currDt = parseDateYMD(ev.date);
          if (prevDt && currDt) {
            const days = Math.max(0, (currDt.getTime() - prevDt.getTime()) / 86400000);
            const dist = Math.max(0, ev.odometer - prevOdo);
            const circ = Math.max(0, calcTotalTrack(snap, "서킷 세션", ev.date) - calcTotalTrack(snap, "서킷 세션", prevDate));
            const gym = Math.max(0, calcTotalTrack(snap, "짐카나 런", ev.date) - calcTotalTrack(snap, "짐카나 런", prevDate));

            const um = lm > 0 ? 100.0 / lm : 0;
            const uk = lk > 0 ? 100.0 / (lk / 1000.0) : 0;
            const uc = lc > 0 ? 100.0 / lc : 0;
            const ug = lg > 0 ? 100.0 / lg : 0;

            const tw = (days / 30.4) * um;
            const dw = (dist / 1000.0) * uk;
            const trw = circ * uc + gym * ug;
            wearPct = Math.round((Math.max(tw, dw) + trw) * 10) / 10;
          }
        }
        history.push({
          date: ev.date,
          odometer: ev.odometer,
          wear_at_replacement: wearPct,
          kind: ev.kind,
        });
        prevDate = ev.date;
        prevOdo = ev.odometer;
      }

      return { item_name: name, history };
    },

    async reorderConsumables(orderList) {
      const sb = getClient();
      await Promise.all(
        (orderList || []).map((item) =>
          sb
            .from("consumables_config")
            .update({ sort_order: toInt(item.sort_order, 0) })
            .eq("item_name", item.item_name || "")
        )
      );
    },

    // ── Log Inserts ──

    async logFuel(data) {
      if (!data.date || !data.odometer || !data.fuel_volume) {
        throw new Error("날짜, 주행거리, 주유량은 필수입니다.");
      }
      const sb = getClient();
      assertOk(
        await sb.from("fueling").insert({
          date: data.date,
          odometer: toInt(data.odometer, 0),
          fuel_volume: toFloat(data.fuel_volume, 0),
          cost: toInt(data.cost, 0),
          created_at: new Date().toISOString(),
        }),
        "logFuel"
      );
    },

    async logMaintenance(data) {
      if (!data.date || !data.item) throw new Error("날짜와 소모품 항목은 필수입니다.");
      let itemName = data.item;
      if (itemName === "기타") {
        const custom = (data.custom_item || "").trim();
        if (!custom) throw new Error("기타 선택 시 직접 입력란을 채워주세요.");
        itemName = custom;
      }
      const sb = getClient();
      assertOk(
        await sb.from("maintenance").insert({
          date: data.date,
          odometer: toIntOrNull(data.odometer),
          item: itemName,
          notes: data.notes || "",
          cost: toInt(data.cost, 0),
          align_f_camber: data.align_f_camber || "",
          align_f_toe: data.align_f_toe || "",
          align_f_caster: data.align_f_caster || "",
          align_r_camber: data.align_r_camber || "",
          align_r_toe: data.align_r_toe || "",
          created_at: new Date().toISOString(),
        }),
        "logMaintenance"
      );
    },

    async logTrack(data) {
      if (!data.date || !data.session_type || !data.count) {
        throw new Error("날짜, 세션 유형, 횟수는 필수입니다.");
      }
      const sb = getClient();
      assertOk(
        await sb.from("track_sessions").insert({
          date: data.date,
          odometer: toIntOrNull(data.odometer),
          session_type: data.session_type,
          count: toInt(data.count, 1),
          cost: toInt(data.cost, 0),
          circuit_name: data.circuit_name || "",
          lap_time: data.lap_time || "",
          tire_pressure: data.tire_pressure || "",
          suspension_damping: data.suspension_damping || "",
          weather: data.weather || "",
          air_temp: data.air_temp !== undefined && data.air_temp !== null ? String(data.air_temp) : "",
          created_at: new Date().toISOString(),
        }),
        "logTrack"
      );
    },

    async getTrackBestLaps() {
      const sb = getClient();
      const rows = assertOk(
        await sb.from("track_sessions").select("*").eq("session_type", "서킷 세션"),
        "getTrackBestLaps"
      );
      const bestMap = new Map();
      for (const r of rows || []) {
        const cName = (r.circuit_name || "").trim();
        const lap = (r.lap_time || "").trim();
        if (!cName || !lap) continue;
        const prev = bestMap.get(cName);
        if (!prev || lap.localeCompare(prev.best_lap) < 0) {
          bestMap.set(cName, {
            circuit: cName,
            best_lap: lap,
            weather: r.weather || "",
            air_temp: r.air_temp || "",
          });
        }
      }
      return Array.from(bestMap.values()).sort((a, b) => a.circuit.localeCompare(b.circuit));
    },

    async logDrive(data, photoFile = null) {
      if (!data.date) throw new Error("날짜는 필수입니다.");
      const photoPath = photoFile ? await fileToDataUrl(photoFile, 1280, 0.8) : data.photo_path || null;
      const sb = getClient();
      assertOk(
        await sb.from("drive_logs").insert({
          date: data.date,
          odometer: toIntOrNull(data.odometer),
          distance: toIntOrNull(data.distance),
          memo: data.memo || "",
          photo_path: photoPath,
          cost: toInt(data.cost, 0),
          created_at: new Date().toISOString(),
        }),
        "logDrive"
      );
    },

    async logInsurance(data) {
      if (!data.renewal_date || !data.expiration_date) throw new Error("갱신일과 만료일은 필수입니다.");
      const sb = getClient();
      assertOk(
        await sb.from("insurance").insert({
          renewal_date: data.renewal_date,
          expiration_date: data.expiration_date,
          cost: toInt(data.cost, 0),
          odometer: toIntOrNull(data.odometer),
          created_at: new Date().toISOString(),
        }),
        "logInsurance"
      );
    },

    async logOdometer(data) {
      if (!data.date || !data.odometer) throw new Error("날짜와 주행거리는 필수입니다.");
      const sb = getClient();
      assertOk(
        await sb.from("odometer_updates").insert({
          date: data.date,
          odometer: toInt(data.odometer, 0),
          created_at: new Date().toISOString(),
        }),
        "logOdometer"
      );
    },

    async logInspection(data) {
      if (!data.date) throw new Error("검사일은 필수입니다.");
      const sb = getClient();
      assertOk(
        await sb.from("maintenance").insert({
          date: data.date,
          odometer: toIntOrNull(data.odometer),
          item: "자동차 종합검사",
          notes: data.notes || "자동차 종합검사 합격",
          cost: toInt(data.cost, 0),
          created_at: new Date().toISOString(),
        }),
        "logInspection"
      );
      if (data.next_expiry_date && parseDateYMD(data.next_expiry_date)) {
        assertOk(
          await sb.from("app_settings").upsert(
            [{ key: "inspection_expiry_date", value: data.next_expiry_date }],
            { onConflict: "key" }
          ),
          "logInspection expiry"
        );
      }
    },

    async logVehicleTax(data) {
      if (!data.date || !data.cost) throw new Error("날짜와 세액은 필수입니다.");
      const sb = getClient();
      assertOk(
        await sb.from("vehicle_tax").insert({
          date: data.date,
          cost: toInt(data.cost, 0),
          notes: data.notes || "",
          created_at: new Date().toISOString(),
        }),
        "logVehicleTax"
      );
    },

    async getAllLogs() {
      const snap = await fetchSnapshot([
        "fueling",
        "maintenance",
        "track_sessions",
        "drive_logs",
        "insurance",
        "vehicle_tax",
        "odometer_updates",
      ]);
      const logs = [];
      for (const r of snap.fueling || []) {
        logs.push({
          table: "fueling",
          id: r.id,
          date: r.date,
          type: "주유",
          odometer: r.odometer,
          fuel_volume: r.fuel_volume,
          desc: `${r.fuel_volume}L 주유`,
          cost: r.cost || 0,
        });
      }
      for (const r of snap.maintenance || []) {
        const isInsp = r.item === "자동차 종합검사";
        logs.push({
          table: "maintenance",
          id: r.id,
          date: r.date,
          type: isInsp ? "종합검사" : "정비",
          odometer: r.odometer,
          desc: isInsp ? (r.notes || "자동차 종합검사") : r.item,
          notes: r.notes || "",
          cost: r.cost || 0,
          item: r.item,
          align_f_camber: r.align_f_camber || "",
          align_f_toe: r.align_f_toe || "",
          align_f_caster: r.align_f_caster || "",
          align_r_camber: r.align_r_camber || "",
          align_r_toe: r.align_r_toe || "",
        });
      }
      for (const r of snap.track_sessions || []) {
        const trackDesc =
          r.session_type === "서킷 세션" ? `${r.session_type} ${r.count} Laps` : `${r.session_type} ${r.count}회`;
        logs.push({
          table: "track_sessions",
          id: r.id,
          date: r.date,
          type: "트랙",
          odometer: r.odometer,
          desc: trackDesc,
          cost: r.cost || 0,
          session_type: r.session_type,
          count: r.count,
          circuit_name: r.circuit_name || "",
          lap_time: r.lap_time || "",
          tire_pressure: r.tire_pressure || "",
          suspension_damping: r.suspension_damping || "",
          weather: r.weather || "",
          air_temp: r.air_temp || "",
        });
      }
      for (const r of snap.drive_logs || []) {
        logs.push({
          table: "drive_logs",
          id: r.id,
          date: r.date,
          type: "주행",
          odometer: r.odometer,
          distance: r.distance,
          memo: r.memo || "",
          desc: r.memo || `${r.distance || ""}km 주행`,
          cost: r.cost || 0,
          photo_path: r.photo_path || "",
        });
      }
      for (const r of snap.insurance || []) {
        logs.push({
          table: "insurance",
          id: r.id,
          date: r.renewal_date,
          type: "보험",
          odometer: r.odometer,
          desc: `보험 갱신 (만료: ${r.expiration_date})`,
          cost: r.cost || 0,
          renewal_date: r.renewal_date,
          expiration_date: r.expiration_date,
        });
      }
      for (const r of snap.vehicle_tax || []) {
        logs.push({
          table: "vehicle_tax",
          id: r.id,
          date: r.date,
          type: "자동차세",
          odometer: null,
          notes: r.notes || "",
          desc: r.notes || "자동차세",
          cost: r.cost || 0,
        });
      }
      for (const r of snap.odometer_updates || []) {
        logs.push({
          table: "odometer_updates",
          id: r.id,
          date: r.date,
          type: "주행거리",
          odometer: r.odometer,
          desc: `${Number(r.odometer || 0).toLocaleString("ko-KR")}km 갱신`,
          cost: 0,
        });
      }
      logs.sort((a, b) => (b.date || "").localeCompare(a.date || "") || (b.id || 0) - (a.id || 0));
      return logs;
    },

    async deleteLog(table, id) {
      const allowed = ["fueling", "maintenance", "track_sessions", "drive_logs", "insurance", "odometer_updates", "vehicle_tax"];
      if (!allowed.includes(table)) throw new Error("잘못된 테이블");
      const sb = getClient();
      assertOk(await sb.from(table).delete().eq("id", id), `deleteLog ${table}`);
    },

    async editLog(table, id, fields) {
      const allowedCols = {
        fueling: { date: "str", odometer: "int", fuel_volume: "float", cost: "int" },
        maintenance: {
          date: "str", odometer: "intNull", item: "str", notes: "str", cost: "int",
          align_f_camber: "str", align_f_toe: "str", align_f_caster: "str",
          align_r_camber: "str", align_r_toe: "str",
        },
        track_sessions: {
          date: "str", odometer: "intNull", session_type: "str", count: "int", cost: "int",
          circuit_name: "str", lap_time: "str", tire_pressure: "str", suspension_damping: "str",
          weather: "str", air_temp: "str",
        },
        drive_logs: { date: "str", odometer: "intNull", distance: "intNull", memo: "str", cost: "int" },
        insurance: { renewal_date: "str", expiration_date: "str", cost: "int", odometer: "intNull" },
        odometer_updates: { date: "str", odometer: "int" },
        vehicle_tax: { date: "str", cost: "int", notes: "str" },
      };
      const spec = allowedCols[table];
      if (!spec) throw new Error("잘못된 테이블");
      const safe = {};
      for (const [k, v] of Object.entries(fields || {})) {
        if (!(k in spec)) continue;
        const kind = spec[k];
        if (kind === "int") safe[k] = toInt(v, 0);
        else if (kind === "intNull") safe[k] = toIntOrNull(v);
        else if (kind === "float") safe[k] = toFloat(v, 0);
        else safe[k] = v ?? "";
      }
      if (Object.keys(safe).length === 0) throw new Error("수정 가능한 필드가 없습니다.");
      const sb = getClient();
      assertOk(await sb.from(table).update(safe).eq("id", id), `editLog ${table}`);
    },

    async getMonthlyStats(monthParam = "") {
      const snap = await fetchSnapshot([
        "fueling",
        "maintenance",
        "track_sessions",
        "drive_logs",
        "insurance",
        "vehicle_tax",
        "odometer_updates",
      ]);

      const monthSet = new Set();
      const dateSources = [
        ["fueling", "date"],
        ["maintenance", "date"],
        ["track_sessions", "date"],
        ["drive_logs", "date"],
        ["insurance", "renewal_date"],
        ["vehicle_tax", "date"],
        ["odometer_updates", "date"],
      ];
      for (const [tbl, dcol] of dateSources) {
        for (const r of snap[tbl] || []) {
          if (r[dcol] && r[dcol].length >= 7) monthSet.add(r[dcol].slice(0, 7));
        }
      }
      const availableMonths = Array.from(monthSet).sort().reverse();
      let month = monthParam;
      if (!month) {
        if (availableMonths.length === 0) {
          return { available_months: [], current_month: "", stats: null, monthly_logs: [] };
        }
        month = availableMonths[0];
      }

      let maxOdo = 0;
      let minOdo = null;
      for (const tbl of ["fueling", "maintenance", "track_sessions", "drive_logs", "odometer_updates"]) {
        for (const r of snap[tbl] || []) {
          if (r.date && r.date.startsWith(month) && r.odometer != null) {
            const v = toInt(r.odometer, 0);
            if (v > maxOdo) maxOdo = v;
            if (minOdo === null || v < minOdo) minOdo = v;
          }
        }
      }
      const monthlyDistance = minOdo !== null && maxOdo > minOdo ? maxOdo - minOdo : 0;

      const frows = (snap.fueling || [])
        .filter((r) => r.date && r.date.startsWith(month))
        .sort((a, b) => a.odometer - b.odometer || a.id - b.id);
      const monthlyEconomy = calcFuelEconomy(frows);

      const sumMonth = (tbl, dcol) =>
        (snap[tbl] || [])
          .filter((r) => r[dcol] && r[dcol].startsWith(month))
          .reduce((acc, r) => acc + toInt(r.cost, 0), 0);

      const fuelCost = sumMonth("fueling", "date");
      const maintCost = sumMonth("maintenance", "date");
      const trackCost = sumMonth("track_sessions", "date");
      const driveCost = sumMonth("drive_logs", "date");
      const insCost = sumMonth("insurance", "renewal_date");
      const taxCost = sumMonth("vehicle_tax", "date");
      const totalCost = fuelCost + maintCost + trackCost + driveCost + insCost + taxCost;

      const monthlyLogs = [];
      for (const r of (snap.fueling || []).filter((x) => x.date && x.date.startsWith(month))) {
        monthlyLogs.push({ type: "주유", date: r.date, odometer: r.odometer, desc: `${r.fuel_volume}L 주유`, cost: r.cost || 0 });
      }
      for (const r of (snap.maintenance || []).filter((x) => x.date && x.date.startsWith(month))) {
        const isInsp = r.item === "자동차 종합검사";
        monthlyLogs.push({ type: isInsp ? "종합검사" : "정비", date: r.date, odometer: r.odometer, desc: isInsp ? (r.notes || "자동차 종합검사") : r.item, notes: r.notes || "", cost: r.cost || 0 });
      }
      for (const r of (snap.track_sessions || []).filter((x) => x.date && x.date.startsWith(month))) {
        const desc = r.session_type === "서킷 세션" ? `${r.session_type} ${r.count} Laps` : `${r.session_type} ${r.count}회`;
        monthlyLogs.push({ type: "트랙", date: r.date, odometer: r.odometer, desc, cost: r.cost || 0 });
      }
      for (const r of (snap.drive_logs || []).filter((x) => x.date && x.date.startsWith(month))) {
        monthlyLogs.push({ type: "주행", date: r.date, odometer: r.odometer, desc: r.memo || `${r.distance || ""}km 주행`, cost: r.cost || 0 });
      }
      for (const r of (snap.insurance || []).filter((x) => x.renewal_date && x.renewal_date.startsWith(month))) {
        monthlyLogs.push({ type: "보험", date: r.renewal_date, odometer: r.odometer, desc: `보험 갱신 (만료: ${r.expiration_date})`, cost: r.cost || 0 });
      }
      for (const r of (snap.vehicle_tax || []).filter((x) => x.date && x.date.startsWith(month))) {
        monthlyLogs.push({ type: "자동차세", date: r.date, odometer: null, desc: r.notes || "자동차세", cost: r.cost || 0 });
      }
      for (const r of (snap.odometer_updates || []).filter((x) => x.date && x.date.startsWith(month))) {
        monthlyLogs.push({ type: "주행거리갱신", date: r.date, odometer: r.odometer, desc: `${Number(r.odometer || 0).toLocaleString("ko-KR")}km 갱신`, cost: 0 });
      }
      monthlyLogs.sort((a, b) => a.date.localeCompare(b.date));

      return {
        available_months: availableMonths,
        current_month: month,
        stats: {
          monthly_distance: monthlyDistance,
          monthly_economy: monthlyEconomy,
          monthly_fuel_cost: fuelCost,
          monthly_maint_cost: maintCost,
          monthly_total_cost: totalCost,
        },
        monthly_logs: monthlyLogs,
      };
    },

    // ── Route Archive ──

    async getRoutes() {
      const sb = getClient();
      const rows = assertOk(
        await sb.from("route_archive").select("*").order("created_at", { ascending: false }).order("id", { ascending: false }),
        "getRoutes"
      );
      return (rows || []).map((r) => ({
        id: r.id,
        title: r.title,
        category: r.category || "",
        location_text: r.location_text || "",
        route_link: r.route_link || "",
        memo: r.memo || "",
        photo_path: r.photo_path || "",
        created_at: r.created_at || "",
      }));
    },

    async addRoute(data, photoFile = null) {
      const title = (data.title || "").trim();
      if (!title) throw new Error("장소명은 필수입니다.");
      const photoPath = photoFile ? await fileToDataUrl(photoFile, 1280, 0.8) : data.photo_path || "";
      const sb = getClient();
      assertOk(
        await sb.from("route_archive").insert({
          title,
          category: data.category || "",
          location_text: data.location_text || "",
          route_link: data.route_link || "",
          memo: data.memo || "",
          photo_path: photoPath,
          created_at: new Date().toISOString(),
        }),
        "addRoute"
      );
    },

    async deleteRoute(id) {
      if (!id) throw new Error("id가 필요합니다.");
      const sb = getClient();
      assertOk(await sb.from("route_archive").delete().eq("id", id), "deleteRoute");
    },

    // ── App Settings & Profile Photo ──

    async getAppSettings() {
      const sb = getClient();
      const rows = assertOk(await sb.from("app_settings").select("*"), "getAppSettings");
      const m = {};
      for (const r of rows || []) m[r.key] = r.value;
      return {
        app_title: m.app_title || "MX-5 ND",
        accent_color: m.accent_color || "#e85d04",
        alert_threshold: m.alert_threshold || "80",
        vehicle_release_date: m.vehicle_release_date || "",
        initial_odometer: m.initial_odometer || "",
        inspection_expiry_date: m.inspection_expiry_date || "2027-02-17",
        sidebar_order: m.sidebar_order || '["home","consumables","monthly","logs","routes"]',
        profile_photo_path: m.profile_photo_path || "",
        profile_photo_landscape: m.profile_photo_landscape || m.profile_photo_path || "",
        profile_photo_portrait: m.profile_photo_portrait || "",
        tune_powertrain: m.tune_powertrain || "",
        tune_suspension_chassis: m.tune_suspension_chassis || "",
        tune_exterior_wheels: m.tune_exterior_wheels || "",
        tune_interior: m.tune_interior || "",
        dark_mode: m.dark_mode || "dark",
        pin_hash: m.pin_hash || "",
        pin_enabled: m.pin_enabled !== undefined ? m.pin_enabled : "true",
      };
    },

    async setAppSettings(data) {
      const editable = [
        "app_title", "accent_color", "alert_threshold", "vehicle_release_date",
        "initial_odometer", "inspection_expiry_date", "sidebar_order",
        "profile_photo_path", "profile_photo_landscape", "profile_photo_portrait",
        "tune_powertrain", "tune_suspension_chassis", "tune_exterior_wheels",
        "tune_interior", "dark_mode", "pin_hash", "pin_enabled",
      ];
      const rows = [];
      for (const k of editable) {
        if (k in (data || {})) {
          rows.push({ key: k, value: String(data[k] ?? "") });
        }
      }
      if (rows.length === 0) return;
      const sb = getClient();
      assertOk(await sb.from("app_settings").upsert(rows, { onConflict: "key" }), "setAppSettings");
    },

    async uploadProfilePhoto(file, slot = "landscape") {
      if (!file) throw new Error("파일이 없습니다.");
      const safeSlot = slot === "portrait" ? "portrait" : "landscape";
      const dataUrl = await fileToDataUrl(file, 1400, 0.84);
      const key = `profile_photo_${safeSlot}`;
      const rows = [{ key, value: dataUrl }];
      if (safeSlot === "landscape") rows.push({ key: "profile_photo_path", value: dataUrl });
      const sb = getClient();
      assertOk(await sb.from("app_settings").upsert(rows, { onConflict: "key" }), "uploadProfilePhoto");
      return {
        message: `프로필 사진(${safeSlot})이 저장되었습니다.`,
        path: dataUrl,
        slot: safeSlot,
        key,
      };
    },

    // ── Reset All ──

    async resetAll() {
      const sb = getClient();
      const resetTables = [
        "fueling", "maintenance", "track_sessions", "drive_logs",
        "insurance", "vehicle_tax", "odometer_updates",
        "consumables", "consumables_config", "settings",
      ];
      for (const t of resetTables) {
        assertOk(await sb.from(t).delete().neq("id", -1), `reset ${t}`);
      }
      _seededOnce = false;
      await ensureSeeded();
      try {
        await sb.rpc("sync_car_log_sequences");
      } catch { /* optional */ }
    },

    // ── CSV Export & Import ──

    async exportCSV() {
      const tables = [
        ["fueling", ["id", "date", "odometer", "fuel_volume", "cost", "created_at"]],
        ["maintenance", ["id", "date", "odometer", "item", "notes", "cost", "align_f_camber", "align_f_toe", "align_f_caster", "align_r_camber", "align_r_toe", "created_at"]],
        ["track_sessions", ["id", "date", "odometer", "session_type", "count", "cost", "circuit_name", "lap_time", "tire_pressure", "suspension_damping", "weather", "air_temp", "created_at"]],
        ["drive_logs", ["id", "date", "odometer", "distance", "memo", "photo_path", "cost", "created_at"]],
        ["insurance", ["id", "renewal_date", "expiration_date", "cost", "odometer", "created_at"]],
        ["vehicle_tax", ["id", "date", "cost", "notes", "created_at"]],
        ["odometer_updates", ["id", "date", "odometer", "created_at"]],
      ];
      const snap = await fetchSnapshot(tables.map((t) => t[0]));
      const esc = (v) => {
        const s = v === null || v === undefined ? "" : String(v);
        return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
      };
      const lines = [];
      for (const [tbl, cols] of tables) {
        lines.push(`=== ${tbl} ===`);
        lines.push(cols.join(","));
        const rows = [...(snap[tbl] || [])].sort((a, b) => a.id - b.id);
        for (const r of rows) {
          lines.push(cols.map((c) => esc(r[c])).join(","));
        }
        lines.push("");
      }
      const blob = new Blob(["\ufeff" + lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
      const ts = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `mx5_carlog_${ts}.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    },

    async importCSV(csvText) {
      const cleanText = String(csvText || "").replace(/^\ufeff/, "");
      const parseLine = (line) => {
        const res = [];
        let cur = "";
        let inQ = false;
        for (let i = 0; i < line.length; i++) {
          const ch = line[i];
          if (inQ) {
            if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
            else if (ch === '"') inQ = false;
            else cur += ch;
          } else {
            if (ch === '"') inQ = true;
            else if (ch === ",") { res.push(cur); cur = ""; }
            else cur += ch;
          }
        }
        res.push(cur);
        return res;
      };

      const TABLE_COLS = {
        fueling: ["date", "odometer", "fuel_volume", "cost", "created_at"],
        maintenance: ["date", "odometer", "item", "notes", "cost", "align_f_camber", "align_f_toe", "align_f_caster", "align_r_camber", "align_r_toe", "created_at"],
        track_sessions: ["date", "odometer", "session_type", "count", "cost", "circuit_name", "lap_time", "tire_pressure", "suspension_damping", "weather", "air_temp", "created_at"],
        drive_logs: ["date", "odometer", "distance", "memo", "photo_path", "cost", "created_at"],
        insurance: ["renewal_date", "expiration_date", "cost", "odometer", "created_at"],
        vehicle_tax: ["date", "cost", "notes", "created_at"],
        odometer_updates: ["date", "odometer", "created_at"],
      };
      const INT_COLS = new Set(["odometer", "cost", "count", "distance"]);
      const FLOAT_COLS = new Set(["fuel_volume"]);

      const lines = cleanText.split(/\r?\n/);
      let currentTable = null;
      let header = [];
      let inserted = 0;
      let skipped = 0;
      const batches = {};

      for (const rawLine of lines) {
        if (!rawLine.trim()) {
          currentTable = null;
          header = [];
          continue;
        }
        const row = parseLine(rawLine);
        if (row.length === 1 && row[0].startsWith("===") && row[0].endsWith("===")) {
          const tbl = row[0].replace(/=/g, "").trim();
          currentTable = TABLE_COLS[tbl] ? tbl : null;
          header = [];
          continue;
        }
        if (!currentTable) continue;
        if (header.length === 0) {
          header = row;
          continue;
        }
        if (row.length !== header.length) {
          skipped++;
          continue;
        }
        const rec = {};
        header.forEach((h, idx) => (rec[h] = row[idx]));
        const out = {};
        for (const col of TABLE_COLS[currentTable]) {
          if (!(col in rec)) continue;
          const v = rec[col];
          if (INT_COLS.has(col)) out[col] = v === "" ? (col === "cost" || col === "count" ? 0 : null) : toInt(v, 0);
          else if (FLOAT_COLS.has(col)) out[col] = toFloat(v, 0);
          else out[col] = v === "" ? null : v;
        }
        if (!batches[currentTable]) batches[currentTable] = [];
        batches[currentTable].push(out);
      }

      const sb = getClient();
      for (const [tbl, rows] of Object.entries(batches)) {
        if (!rows.length) continue;
        const { error } = await sb.from(tbl).insert(rows);
        if (error) skipped += rows.length;
        else inserted += rows.length;
      }
      return { message: `가져오기 완료: ${inserted}건 추가, ${skipped}건 건너뜀` };
    },

    // ── Full JSON Backup & Restore (설정 탭 전용) ──

    async exportJSON() {
      await ensureSeeded();
      const snap = await fetchSnapshot(ALL_TABLES);
      const payload = {
        app: "MX-5 ND2 Roadster Log",
        schema_version: 2,
        exported_at: new Date().toISOString(),
        tables: snap,
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
      const ts = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `mx5_full_backup_${ts}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
      const totalRows = Object.values(snap).reduce((s, arr) => s + arr.length, 0);
      return { message: `전체 JSON 백업 완료 (${totalRows}건)` };
    },

    async importJSON(jsonText) {
      let parsed;
      try {
        parsed = JSON.parse(jsonText);
      } catch {
        throw new Error("올바른 JSON 파일이 아닙니다.");
      }
      const tables = parsed && parsed.tables ? parsed.tables : parsed;
      if (!tables || typeof tables !== "object") {
        throw new Error("백업 데이터 형식이 올바르지 않습니다.");
      }

      const sb = getClient();
      let restoredCount = 0;

      for (const tbl of ALL_TABLES) {
        if (!Array.isArray(tables[tbl])) continue;
        const rows = tables[tbl];
        if (rows.length === 0) continue;

        let conflictCol = "id";
        if (tbl === "app_settings" || tbl === "settings") conflictCol = "key";
        else if (tbl === "consumables_config" || tbl === "consumables") conflictCol = "item_name";

        // 청크 단위 업서트 (대용량 base64 사진 포함 시 페이로드 보호)
        const chunkSize = 50;
        for (let i = 0; i < rows.length; i += chunkSize) {
          const chunk = rows.slice(i, i + chunkSize).map((r) => {
            const copy = { ...r };
            if (conflictCol !== "id" && "id" in copy) {
              delete copy.id;
            }
            return copy;
          });
          const res = await sb.from(tbl).upsert(chunk, { onConflict: conflictCol });
          assertOk(res, `importJSON ${tbl}`);
          restoredCount += chunk.length;
        }
      }

      try {
        await sb.rpc("sync_car_log_sequences");
      } catch { /* ignore if RPC not installed */ }

      _seededOnce = true;
      return { message: `JSON 복원 완료: 총 ${restoredCount}건이 안전하게 반영되었습니다.` };
    },
  };

  global.CarLogDB = CarLogDB;
})(window);
