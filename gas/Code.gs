/**
 * CampingBook - 홋타라카시 캠핑장 공식 메일 -> Slack 즉시/반복 알림 (Google Apps Script)
 *
 * [필수 스크립트 속성 (Script Properties)]
 *   - SLACK_BOT_TOKEN  : AlramBot Bot User OAuth Token (xoxb-...)
 *   - SLACK_CHANNEL_ID : 알림을 받을 Slack 사용자 ID 또는 채널 ID (예: U01UUJKEJ6Q)
 *
 * [선택 스크립트 속성]
 *   - TARGET_DATES              : 특정 날짜만 빈자리 알림 받고 싶을 때 (예: 2027-03-19,2027-03-20)
 *   - REPEAT_ALARM_INTERVAL_MIN : 미확인 반복 알람 간격(분), 기본값 1
 *   - REPEAT_ALARM_MAX_COUNT    : 미확인 반복 알람 최대 횟수, 기본값 30
 *   - GAS_WEB_APP_URL           : 웹 앱 배포 URL (설정 시 Slack 카드에 [알람 끄기]/[예약 완료] 버튼 추가)
 */

var NOTIFIED_LABEL_NAME = "CampingBook_Notified";
var NOTIFIED_IDS_PROPERTY = "NOTIFIED_MESSAGE_IDS";
var MAX_STORED_MESSAGE_IDS = 200;

var ACTIVE_ALARM_PROPERTY = "ACTIVE_ALARM_STATE";
var BOOKING_COMPLETED_PROPERTY = "BOOKING_COMPLETED";
var DAILY_STATS_PROPERTY = "DAILY_STATS";
var CONSECUTIVE_ERRORS_PROPERTY = "CONSECUTIVE_ERRORS";
var ERROR_ALERT_SENT_PROPERTY = "ERROR_ALERT_SENT";
var ACK_SECRET_PROPERTY = "ACK_SECRET";

var DEFAULT_REPEAT_INTERVAL_MIN = 1;
var DEFAULT_REPEAT_MAX_COUNT = 30;

var DEFAULT_RESERVATION_URL =
  "https://www3.yadosys.com/reserve/ja/room/calendar/147/ehejfcebejdheigbgihfgpdn/all";
var PLAN_CALENDAR_URL =
  "https://www3.yadosys.com/reserve/ja/plan/calendar/147/ehejfcebejdheigbgihfgpdn/all";

var PREFERRED_DATES = ["2027-03-19", "2027-03-20"];
var PRIORITY_SITES = [
  "区画⑨",
  "区画①",
  "区画②",
  "区画③",
  "区画⑧",
  "区画サイト⑨",
  "区画サイト①",
  "区画サイト②",
  "区画サイト③",
  "区画サイト⑧",
  "頂上①",
  "頂上②",
  "頂上サイト①",
  "頂上サイト②",
];
var BOOKING_GUIDE_TEXT =
  "우선순위: 区画⑨ > ① > ② > ③ > ⑧ > 頂上① > ② | 인원: 대인 1명 + 대인 추가 2명(총 3명) / 렌터카 1대";

var CAMPGROUND_KEYWORDS = [
  "ほったらかし",
  "hottarakashi",
  "ホットラカシ",
  "yadosys.com",
  "홋타라카시",
];

var VACANCY_KEYWORDS = [
  "空室お知らせ",
  "空室通知",
  "空室が出ました",
  "空きが出ました",
  "空室のご案内",
  "キャンセルが出ました",
  "빈자리",
  "空サイトお知らせ",
  "空きサイトお知らせ",
  "空サイトのお知らせ",
  "空きサイトのお知らせ",
  "空サイトが出ました",
  "空きサイトが出ました",
  "空サイトが発生",
  "空きサイトが発生",
  "空きが発生",
  "空きがでました",
  "空サイトのご案内",
  "空きサイトのご案内",
  "空室のお知らせ",
  "空室が発生",
  "空室情報",
  "空サイト情報",
  "キャンセルが発生",
  "予約が可能",
];

var EXCLUDE_KEYWORDS = [
  "登録完了",
  "登録を受け付け",
  "ご予約ありがとう",
  "予約完了",
  "キャンセル完了",
  "解除完了",
  "お申込みを受付け",
  "申込みを受付け",
  "お申し込みを受付け",
  "申し込みを受付け",
  "お申込みをいただき",
  "お申し込みをいただき",
  "自動返信メール",
];

var SITE_KEYWORDS = [
  "区画⑨",
  "区画①",
  "区画②",
  "区画③",
  "区画⑧",
  "区画サイト⑨",
  "区画サイト①",
  "区画サイト②",
  "区画サイト③",
  "区画サイト⑧",
  "頂上①",
  "頂上②",
  "頂上サイト①",
  "頂上サイト②",
  "ダイノジサイト",
  "ハナレサイト",
  "ぼっちサイト",
  "芝サイト",
  "頂上サイト",
  "横浜サイト",
  "兄の小屋",
  "弟の小屋",
  "おばさんち",
  "ジョーの小屋",
  "ジョニーの小屋",
  "トレタハウス",
  "区画サイト",
];

/**
 * 1분 감시 트리거 + 매일 07시 일일 요약 로그 트리거를 한 번에 등록한다. (최초 1회 실행)
 */
function setupAllTriggers() {
  var triggers = ScriptApp.getProjectTriggers();
  for (var i = 0; i < triggers.length; i++) {
    var fn = triggers[i].getHandlerFunction();
    if (fn === "checkCampingVacancyEmails" || fn === "sendDailySummaryToSlack") {
      ScriptApp.deleteTrigger(triggers[i]);
    }
  }

  ScriptApp.newTrigger("checkCampingVacancyEmails")
    .timeBased()
    .everyMinutes(1)
    .create();

  ScriptApp.newTrigger("sendDailySummaryToSlack")
    .timeBased()
    .everyDays(1)
    .atHour(7)
    .create();

  getOrCreateAckSecret_();
  Logger.log("1분 감시 트리거 및 매일 07시 일일 로그 트리거가 등록되었습니다.");
}

/**
 * 1분 주기 감시 트리거만 등록한다. (하위 호환 유지)
 */
function setupTriggerEveryMinute() {
  var triggers = ScriptApp.getProjectTriggers();
  for (var i = 0; i < triggers.length; i++) {
    if (triggers[i].getHandlerFunction() === "checkCampingVacancyEmails") {
      ScriptApp.deleteTrigger(triggers[i]);
    }
  }
  ScriptApp.newTrigger("checkCampingVacancyEmails")
    .timeBased()
    .everyMinutes(1)
    .create();
  Logger.log("1분 주기 트리거가 등록되었습니다.");
}

/**
 * Slack 연동 확인용 테스트 메시지를 전송한다.
 */
function testSlackNotification() {
  var props = getSlackProperties_();
  var payload = {
    channel: props.channelId,
    text: "⛺ [CampingBook GAS] AlramBot Slack 알림 연동 테스트가 정상 완료되었습니다.",
    blocks: [
      {
        type: "header",
        text: {
          type: "plain_text",
          text: "⛺ CampingBook (24시간 GAS) 알림 테스트",
          emoji: true,
        },
      },
      {
        type: "section",
        text: {
          type: "mrkdwn",
          text:
            "*Google Apps Script* 연동이 정상 작동 중입니다.\n" +
            "홋타라카시 캠핑장 공식 빈자리 메일이 도착하면 1분 이내에 이 채널로 알림을 전송합니다.",
        },
      },
    ],
  };
  postToSlack_(props.botToken, payload);
}

/**
 * 실제 빈자리 알림 카드(번역된 제목/날짜/사이트/예약 체크리스트/버튼 포함) 포맷을 Slack으로 미리 테스트한다.
 */
function testSampleVacancyAlert() {
  var props = getSlackProperties_();
  var sampleSubject = "【ほったらかしキャンプ場】空サイトお知らせ通知 (테스트)";
  var sampleBody =
    "ほったらかしキャンプ場 空サイトお知らせサービスをご利用いただきありがとうございます。\n\n" +
    "ご登録いただいた日程に空きが発生しましたのでお知らせいたします。\n" +
    "宿泊日：2027年3月20日(土)\n" +
    "対象サイト：区画⑨ / 頂上①\n\n" +
    DEFAULT_RESERVATION_URL;

  var translatedSubject = translateSubjectToKorean_(sampleSubject);
  var bodySummary = summarizeAndTranslateBody_(sampleBody);
  var datesInfo = extractDates_(sampleBody);
  var sites = findMatchedKeywords_(sampleBody.toLowerCase(), SITE_KEYWORDS);
  var isPriorityMatch = checkPriorityMatch_(datesInfo.normalized, sites);

  var payload = buildVacancySlackPayload_(
    props.channelId,
    translatedSubject,
    new Date(),
    datesInfo.raw,
    sites,
    DEFAULT_RESERVATION_URL,
    bodySummary,
    isPriorityMatch,
    props
  );
  postToSlack_(props.botToken, payload);
  Logger.log("샘플 빈자리 알림 카드 테스트 전송 완료");
}

/**
 * 일반 홋타라카시 메일(제목/본문 정리 번역, 링크 없음) 알림 포맷을 Slack으로 테스트한다.
 */
function testSampleGeneralMailAlert() {
  var props = getSlackProperties_();
  var sampleSubject = "【ほったらかしキャンプ場】空サイトお知らせのお申込みを受付けました";
  var sampleBody =
    "※本メールは、株式会社通が運営する「ほったらかしキャンプ場」の空サイトお知らせサービスをお申込みいただいたお客様への自動返信メールです。\n" +
    "--------------------------------------------------\n" +
    "■お申込み内容\n" +
    "・代表者様名 ： YOO KIJONG\n" +
    "・ご宿泊希望日 ： 2027年3月20日から1泊\n" +
    "・ご希望のお部屋 ： 区画サイト① 区画サイト②\n" +
    "・特記事項 ： 大人3名（大人1名＋大人追加2名）での利用を希望します。\n" +
    "--------------------------------------------------\n" +
    "■株式会社通\nほったらかしキャンプ場\n住所：〒405-0036 山梨県山梨市矢坪1669-25";

  var translatedSubject = translateSubjectToKorean_(sampleSubject);
  var bodySummary = summarizeAndTranslateBody_(sampleBody);
  var payload = buildGeneralMailSlackPayload_(
    props.channelId,
    translatedSubject,
    new Date(),
    bodySummary
  );
  postToSlack_(props.botToken, payload);
  Logger.log("샘플 일반 메일 알림 테스트 전송 완료: " + translatedSubject);
}

/**
 * 미확인 시 1분 반복 알람 + [알람 끄기] 버튼 동작을 실제로 시험한다.
 * 테스트 중지 시 Slack 버튼 또는 stopActiveAlarm() 함수를 실행하세요.
 */
function testRepeatAlarmStart() {
  var props = getSlackProperties_();
  var nowMs = Date.now();
  var sampleAlarm = {
    id: "test-" + nowMs,
    subject: "[테스트] 홋타라카시 캠핑장 빈자리 알림",
    dates: ["2027년 3월 20일"],
    sites: ["区画⑨"],
    reservationUrl: DEFAULT_RESERVATION_URL,
    createdAtMs: nowMs,
    lastSentAtMs: nowMs,
    count: 1,
    isPriorityMatch: true,
  };
  saveActiveAlarm_(sampleAlarm);

  var payload = buildRepeatAlarmSlackPayload_(props.channelId, sampleAlarm, props);
  postToSlack_(props.botToken, payload);
  Logger.log("반복 알람 테스트 시작됨 (1분마다 재알람, stopActiveAlarm() 또는 버튼으로 중지)");
}

/**
 * 현재 울리고 있는 반복 알람을 수동으로 즉시 중지한다.
 */
function stopActiveAlarm() {
  var props = getSlackProperties_();
  clearActiveAlarm_();
  postToSlack_(props.botToken, {
    channel: props.channelId,
    text: "✅ [CampingBook] 빈자리 반복 알람이 수동으로 중지되었습니다.",
  });
  Logger.log("활성 반복 알람이 중지되었습니다.");
}

/**
 * 예약을 최종 완료했을 때 호출: 반복 알람·감시·일일 로그를 모두 정지한다.
 */
function markBookingCompleted() {
  var props = getSlackProperties_();
  clearActiveAlarm_();
  PropertiesService.getScriptProperties().setProperty(BOOKING_COMPLETED_PROPERTY, "true");
  postToSlack_(props.botToken, {
    channel: props.channelId,
    text: "🎉 [CampingBook] 홋타라카시 캠핑장 예약 완료 처리됨 — 이후 메일 감시 및 일일 로그를 중단합니다.",
  });
  Logger.log("예약 완료 상태로 전환되었습니다.");
}

/**
 * 예약 완료 상태를 해제하고 메일 감시를 재개한다.
 */
function resumeMonitoring() {
  var props = getSlackProperties_();
  PropertiesService.getScriptProperties().setProperty(BOOKING_COMPLETED_PROPERTY, "false");
  postToSlack_(props.botToken, {
    channel: props.channelId,
    text: "▶️ [CampingBook] 홋타라카시 캠핑장 빈자리 감시가 재개되었습니다.",
  });
  Logger.log("메일 감시가 재개되었습니다.");
}

/**
 * Slack 카드의 [알람 끄기] / [예약 완료] / [감시 재개] 버튼 요청을 처리하는 웹 앱 엔드포인트.
 */
function doGet(e) {
  var params = (e && e.parameter) || {};
  var action = String(params.action || "").trim();
  var token = String(params.token || "").trim();
  var secret = getOrCreateAckSecret_();

  if (!token || token !== secret) {
    return buildHtmlPage_(
      "인증 실패",
      "잘못된 요청 토큰입니다.",
      "Apps Script의 최신 Slack 알림 버튼 링크를 사용해 주세요."
    );
  }

  var props = getSlackProperties_();
  if (action === "ack") {
    clearActiveAlarm_();
    postToSlack_(props.botToken, {
      channel: props.channelId,
      text: "✅ [CampingBook] 빈자리 알람 확인 완료 — 1분 반복 알람이 중지되었습니다.",
    });
    return buildHtmlPage_(
      "알람 확인 완료",
      "반복 알람이 중지되었습니다.",
      "새로운 빈자리 메일이 도착하면 다시 알림이 울립니다."
    );
  }

  if (action === "booked") {
    clearActiveAlarm_();
    PropertiesService.getScriptProperties().setProperty(BOOKING_COMPLETED_PROPERTY, "true");
    postToSlack_(props.botToken, {
      channel: props.channelId,
      text: "🎉 [CampingBook] 홋타라카시 캠핑장 예약 완료 처리됨 — 이후 감시 및 일일 로그를 중단합니다.",
    });
    return buildHtmlPage_(
      "예약 완료 처리",
      "예약 완료로 기록되었습니다!",
      "반복 알람과 일일 요약 로그가 모두 중지되었습니다. 다시 켜려면 Apps Script에서 resumeMonitoring()을 실행하세요."
    );
  }

  if (action === "resume") {
    PropertiesService.getScriptProperties().setProperty(BOOKING_COMPLETED_PROPERTY, "false");
    postToSlack_(props.botToken, {
      channel: props.channelId,
      text: "▶️ [CampingBook] 홋타라카시 캠핑장 감시가 재개되었습니다.",
    });
    return buildHtmlPage_(
      "감시 재개 완료",
      "캠핑장 빈자리 감시가 재개되었습니다.",
      "1분 주기로 Gmail을 계속 확인합니다."
    );
  }

  return buildHtmlPage_("안내", "알 수 없는 요청입니다.", "지원되는 action: ack, booked, resume");
}

/**
 * 최근 1일 이내 Gmail을 조회하여 홋타라카시 캠핑장 메일이 있으면 Slack으로 전송하고,
 * 미확인 빈자리 알람이 활성 상태이면 설정된 간격(기본 1분)으로 반복 알림을 보낸다.
 */
function checkCampingVacancyEmails() {
  if (isBookingCompleted_()) {
    Logger.log("예약 완료 상태(BOOKING_COMPLETED=true)이므로 감시를 건너뜁니다.");
    return;
  }

  var props = getSlackProperties_();
  var stats = loadDailyStats_();
  stats.checks = (stats.checks || 0) + 1;
  stats.lastCheckAt = formatNowKst_();

  try {
    var notifiedLabel = getOrCreateLabel_(NOTIFIED_LABEL_NAME);
    var targetDates = parseTargetDates_(props.targetDatesRaw);
    var notifiedIds = loadNotifiedMessageIds_();
    var notifiedMap = {};
    for (var k = 0; k < notifiedIds.length; k++) {
      notifiedMap[notifiedIds[k]] = true;
    }

    var query =
      '(from:yadosys.com OR from:hottarakashi OR "ほったらかし" OR "hottarakashi" OR "ホットラカシ") newer_than:1d';
    var threads = GmailApp.search(query, 0, 20);
    var sentCount = 0;

    for (var i = 0; i < threads.length; i++) {
      var thread = threads[i];
      var messages = thread.getMessages();
      var sentInThread = false;

      for (var j = 0; j < messages.length; j++) {
        var msg = messages[j];
        var msgId = msg.getId();
        if (notifiedMap[msgId]) {
          continue;
        }

        var subject = msg.getSubject() || "";
        var sender = msg.getFrom() || "";
        var body = msg.getPlainBody() || msg.getBody() || "";
        var combined = subject + "\n" + body;
        var combinedLower = (sender + "\n" + combined).toLowerCase();

        if (!containsAny_(combinedLower, CAMPGROUND_KEYWORDS)) {
          Logger.log("스킵(캠핑장 키워드 미일치): " + subject);
          continue;
        }

        var translatedSubject = translateSubjectToKorean_(subject);
        var bodySummary = summarizeAndTranslateBody_(body);
        var datesInfo = extractDates_(combined);
        var isVacancyAlert =
          !containsAny_(combinedLower, EXCLUDE_KEYWORDS) &&
          containsAny_(combinedLower, VACANCY_KEYWORDS) &&
          (targetDates.length === 0 || hasAnyTargetDate_(datesInfo.normalized, targetDates));

        var payload;
        if (isVacancyAlert) {
          var sites = findMatchedKeywords_(combinedLower, SITE_KEYWORDS);
          var reservationUrl = extractReservationUrl_(combined);
          var isPriorityMatch = checkPriorityMatch_(datesInfo.normalized, sites);

          payload = buildVacancySlackPayload_(
            props.channelId,
            translatedSubject,
            msg.getDate(),
            datesInfo.raw,
            sites,
            reservationUrl,
            bodySummary,
            isPriorityMatch,
            props
          );
          postToSlack_(props.botToken, payload);

          // 미확인 1분 반복 알람 등록
          var nowMs = Date.now();
          saveActiveAlarm_({
            id: msgId,
            subject: translatedSubject,
            dates: datesInfo.raw,
            sites: sites,
            reservationUrl: reservationUrl,
            createdAtMs: nowMs,
            lastSentAtMs: nowMs,
            count: 1,
            isPriorityMatch: isPriorityMatch,
          });
          stats.vacancyMails = (stats.vacancyMails || 0) + 1;
        } else {
          payload = buildGeneralMailSlackPayload_(
            props.channelId,
            translatedSubject,
            msg.getDate(),
            bodySummary
          );
          postToSlack_(props.botToken, payload);
          stats.generalMails = (stats.generalMails || 0) + 1;
        }

        notifiedMap[msgId] = true;
        notifiedIds.push(msgId);
        sentInThread = true;
        sentCount++;
      }

      if (sentInThread) {
        thread.addLabel(notifiedLabel);
      }
    }

    if (sentCount > 0) {
      saveNotifiedMessageIds_(notifiedIds);
    }

    // 기존 활성 빈자리 알람이 있으면 간격에 맞춰 재알람 처리
    var repeated = processActiveRepeatAlarm_(props);
    if (repeated) {
      stats.repeatAlarms = (stats.repeatAlarms || 0) + 1;
    }

    resetConsecutiveErrors_();
    saveDailyStats_(stats);
    Logger.log(
      "조회 스레드: " +
        threads.length +
        "건, 신규 알림: " +
        sentCount +
        "건, 재알람: " +
        (repeated ? "1건" : "0건")
    );
  } catch (err) {
    stats.errors = (stats.errors || 0) + 1;
    saveDailyStats_(stats);
    recordErrorAndNotifyIfNeeded_(props, err);
    throw err;
  }
}

/**
 * 매일 07시 실행: 전날 07:00 ~ 당일 07:00 실행 현황을 Slack으로 요약 발송한다.
 */
function sendDailySummaryToSlack() {
  if (isBookingCompleted_()) {
    Logger.log("예약 완료 상태이므로 일일 요약 로그를 발송하지 않습니다.");
    return;
  }

  var props = getSlackProperties_();
  var stats = loadDailyStats_();
  var nowStr = formatNowKst_();
  var periodStart = stats.periodStartAt || "집계 시작";

  var text =
    "📊 *홋타라카시 캠핑장 일일 감시 로그*\n" +
    "• 집계 구간: `" + periodStart + "` ~ `" + nowStr + "`\n" +
    "• 총 점검 횟수: *" + (stats.checks || 0) + "회*\n" +
    "• 빈자리 메일 감지: *" + (stats.vacancyMails || 0) + "건*\n" +
    "• 일반 메일 알림: *" + (stats.generalMails || 0) + "건*\n" +
    "• 미확인 반복 알람: *" + (stats.repeatAlarms || 0) + "회*\n" +
    "• 오류 발생: *" + (stats.errors || 0) + "건*\n" +
    "• 상태: 정상 감시 중 (대상: `2027-03-19` / `2027-03-20`)";

  postToSlack_(props.botToken, {
    channel: props.channelId,
    text: "📊 [CampingBook 일일 로그] 점검 " + (stats.checks || 0) + "회 / 빈자리 " + (stats.vacancyMails || 0) + "건 / 오류 " + (stats.errors || 0) + "건",
    blocks: [
      {
        type: "section",
        text: { type: "mrkdwn", text: text },
      },
    ],
  });

  saveDailyStats_({
    periodStartAt: nowStr,
    checks: 0,
    vacancyMails: 0,
    generalMails: 0,
    repeatAlarms: 0,
    errors: 0,
    lastCheckAt: nowStr,
  });
  Logger.log("일일 요약 로그 Slack 발송 완료");
}

function processActiveRepeatAlarm_(props) {
  var alarm = loadActiveAlarm_();
  if (!alarm) {
    return false;
  }

  var nowMs = Date.now();
  var intervalMs = props.repeatIntervalMin * 60 * 1000;
  if (nowMs - (alarm.lastSentAtMs || 0) < intervalMs) {
    return false;
  }

  if ((alarm.count || 1) >= props.repeatMaxCount) {
    postToSlack_(props.botToken, {
      channel: props.channelId,
      text:
        "⏹️ [CampingBook] 최대 반복 알람 횟수(" +
        props.repeatMaxCount +
        "회)에 도달해 반복 알람을 자동 종료합니다. 예약 링크: " +
        (alarm.reservationUrl || DEFAULT_RESERVATION_URL),
    });
    clearActiveAlarm_();
    return false;
  }

  alarm.count = (alarm.count || 1) + 1;
  alarm.lastSentAtMs = nowMs;

  var payload = buildRepeatAlarmSlackPayload_(props.channelId, alarm, props);
  postToSlack_(props.botToken, payload);
  saveActiveAlarm_(alarm);
  return true;
}

function buildRepeatAlarmSlackPayload_(channelId, alarm, props) {
  var datesText = alarm.dates && alarm.dates.length > 0 ? alarm.dates.join(", ") : "메일 본문 확인";
  var sitesText = alarm.sites && alarm.sites.length > 0 ? alarm.sites.join(", ") : "전체 / 본문 확인";
  var reservationUrl = alarm.reservationUrl || DEFAULT_RESERVATION_URL;
  var priorityBadge = alarm.isPriorityMatch ? "🔥 최우선 조건 일치 | " : "";

  var blocks = [
    {
      type: "header",
      text: {
        type: "plain_text",
        text: "🚨 [미확인 재알람 #" + alarm.count + "] 빈자리 확인 필요!",
        emoji: true,
      },
    },
    {
      type: "section",
      text: {
        type: "mrkdwn",
        text:
          priorityBadge +
          "*날짜:* " + datesText + " | *사이트:* " + sitesText + "\n" +
          "*안내:* " + BOOKING_GUIDE_TEXT,
      },
    },
  ];

  var actionElements = [
    {
      type: "button",
      text: { type: "plain_text", text: "예약 페이지 바로가기", emoji: true },
      style: "primary",
      url: reservationUrl,
    },
  ];
  appendControlButtons_(actionElements, props);
  blocks.push({ type: "actions", elements: actionElements });

  return {
    channel: channelId,
    text: "🚨 [미확인 재알람 #" + alarm.count + "] " + (alarm.subject || "홋타라카시 빈자리") + " | " + reservationUrl,
    blocks: blocks,
    unfurl_links: false,
  };
}

function appendControlButtons_(elements, props) {
  if (!props.webAppUrl) {
    return;
  }
  var ackUrl = buildActionUrl_(props.webAppUrl, "ack", props.ackSecret);
  var bookedUrl = buildActionUrl_(props.webAppUrl, "booked", props.ackSecret);
  elements.push({
    type: "button",
    text: { type: "plain_text", text: "🔕 알람 끄기 (확인)", emoji: true },
    url: ackUrl,
  });
  elements.push({
    type: "button",
    text: { type: "plain_text", text: "🎉 예약 완료", emoji: true },
    style: "danger",
    url: bookedUrl,
  });
}

function buildActionUrl_(baseUrl, action, secret) {
  var sep = baseUrl.indexOf("?") === -1 ? "?" : "&";
  return (
    baseUrl +
    sep +
    "action=" +
    encodeURIComponent(action) +
    "&token=" +
    encodeURIComponent(secret)
  );
}

function getSlackProperties_() {
  var scriptProps = PropertiesService.getScriptProperties();
  var botToken = (scriptProps.getProperty("SLACK_BOT_TOKEN") || "").trim();
  var channelId = (scriptProps.getProperty("SLACK_CHANNEL_ID") || "").trim();
  var targetDatesRaw = (scriptProps.getProperty("TARGET_DATES") || "").trim();
  var webAppUrl = (scriptProps.getProperty("GAS_WEB_APP_URL") || "").trim();

  var intervalRaw = parseInt(
    scriptProps.getProperty("REPEAT_ALARM_INTERVAL_MIN") || String(DEFAULT_REPEAT_INTERVAL_MIN),
    10
  );
  var maxCountRaw = parseInt(
    scriptProps.getProperty("REPEAT_ALARM_MAX_COUNT") || String(DEFAULT_REPEAT_MAX_COUNT),
    10
  );

  if (!botToken) {
    throw new Error("Script Properties에 SLACK_BOT_TOKEN을 설정하세요.");
  }
  if (!channelId) {
    throw new Error("Script Properties에 SLACK_CHANNEL_ID를 설정하세요.");
  }

  return {
    botToken: botToken,
    channelId: channelId,
    targetDatesRaw: targetDatesRaw,
    webAppUrl: webAppUrl,
    repeatIntervalMin: isNaN(intervalRaw) || intervalRaw < 1 ? DEFAULT_REPEAT_INTERVAL_MIN : intervalRaw,
    repeatMaxCount: isNaN(maxCountRaw) || maxCountRaw < 1 ? DEFAULT_REPEAT_MAX_COUNT : maxCountRaw,
    ackSecret: getOrCreateAckSecret_(),
  };
}

function getOrCreateAckSecret_() {
  var scriptProps = PropertiesService.getScriptProperties();
  var secret = (scriptProps.getProperty(ACK_SECRET_PROPERTY) || "").trim();
  if (!secret) {
    secret = Utilities.getUuid();
    scriptProps.setProperty(ACK_SECRET_PROPERTY, secret);
  }
  return secret;
}

function isBookingCompleted_() {
  var val = PropertiesService.getScriptProperties().getProperty(BOOKING_COMPLETED_PROPERTY);
  return String(val || "").toLowerCase() === "true";
}

function loadActiveAlarm_() {
  var raw = PropertiesService.getScriptProperties().getProperty(ACTIVE_ALARM_PROPERTY);
  if (!raw) {
    return null;
  }
  try {
    return JSON.parse(raw);
  } catch (e) {
    return null;
  }
}

function saveActiveAlarm_(alarm) {
  PropertiesService.getScriptProperties().setProperty(
    ACTIVE_ALARM_PROPERTY,
    JSON.stringify(alarm)
  );
}

function clearActiveAlarm_() {
  PropertiesService.getScriptProperties().deleteProperty(ACTIVE_ALARM_PROPERTY);
}

function loadDailyStats_() {
  var raw = PropertiesService.getScriptProperties().getProperty(DAILY_STATS_PROPERTY);
  if (raw) {
    try {
      var parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object") {
        return parsed;
      }
    } catch (e) {}
  }
  return {
    periodStartAt: formatNowKst_(),
    checks: 0,
    vacancyMails: 0,
    generalMails: 0,
    repeatAlarms: 0,
    errors: 0,
    lastCheckAt: "",
  };
}

function saveDailyStats_(stats) {
  PropertiesService.getScriptProperties().setProperty(
    DAILY_STATS_PROPERTY,
    JSON.stringify(stats)
  );
}

function resetConsecutiveErrors_() {
  var scriptProps = PropertiesService.getScriptProperties();
  if (scriptProps.getProperty(CONSECUTIVE_ERRORS_PROPERTY)) {
    scriptProps.deleteProperty(CONSECUTIVE_ERRORS_PROPERTY);
  }
  if (scriptProps.getProperty(ERROR_ALERT_SENT_PROPERTY)) {
    scriptProps.deleteProperty(ERROR_ALERT_SENT_PROPERTY);
  }
}

function recordErrorAndNotifyIfNeeded_(props, err) {
  var scriptProps = PropertiesService.getScriptProperties();
  var count = parseInt(scriptProps.getProperty(CONSECUTIVE_ERRORS_PROPERTY) || "0", 10) + 1;
  scriptProps.setProperty(CONSECUTIVE_ERRORS_PROPERTY, String(count));

  var alreadySent = scriptProps.getProperty(ERROR_ALERT_SENT_PROPERTY) === "true";
  if (count >= 3 && !alreadySent) {
    try {
      postToSlack_(props.botToken, {
        channel: props.channelId,
        text: "⚠️ [CampingBook GAS 오류] 연속 " + count + "회 실행 오류가 발생했습니다: " + err,
      });
      scriptProps.setProperty(ERROR_ALERT_SENT_PROPERTY, "true");
    } catch (notifyErr) {
      Logger.log("오류 알림 전송 실패: " + notifyErr);
    }
  }
}

function formatNowKst_() {
  return Utilities.formatDate(new Date(), "Asia/Seoul", "yyyy-MM-dd HH:mm:ss");
}

function checkPriorityMatch_(normalizedDates, detectedSites) {
  var dateHit = false;
  for (var i = 0; i < normalizedDates.length; i++) {
    if (PREFERRED_DATES.indexOf(normalizedDates[i]) !== -1) {
      dateHit = true;
      break;
    }
  }
  var siteHit = false;
  for (var j = 0; j < detectedSites.length; j++) {
    if (PRIORITY_SITES.indexOf(detectedSites[j]) !== -1) {
      siteHit = true;
      break;
    }
  }
  return dateHit || siteHit;
}

function buildHtmlPage_(title, heading, message) {
  var html =
    '<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    "<title>" + title + "</title>" +
    '<style>body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:#f5f7fa;margin:0;padding:24px;display:flex;justify-content:center;align-items:center;min-height:100vh;}' +
    ".card{background:#fff;border-radius:16px;padding:28px 24px;max-width:420px;width:100%;box-shadow:0 8px 24px rgba(0,0,0,0.08);text-align:center;}" +
    "h1{font-size:20px;margin:0 0 12px;color:#111827;}p{font-size:15px;line-height:1.5;color:#4b5563;margin:0;}</style>" +
    "</head><body><div class='card'><h1>" + heading + "</h1><p>" + message + "</p></div></body></html>";
  return HtmlService.createHtmlOutput(html).setTitle(title);
}

function loadNotifiedMessageIds_() {
  var raw = PropertiesService.getScriptProperties().getProperty(NOTIFIED_IDS_PROPERTY);
  if (!raw) {
    return [];
  }
  try {
    var parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch (e) {
    return [];
  }
}

function saveNotifiedMessageIds_(ids) {
  var trimmed =
    ids.length > MAX_STORED_MESSAGE_IDS
      ? ids.slice(ids.length - MAX_STORED_MESSAGE_IDS)
      : ids;
  PropertiesService.getScriptProperties().setProperty(
    NOTIFIED_IDS_PROPERTY,
    JSON.stringify(trimmed)
  );
}

function getOrCreateLabel_(labelName) {
  var label = GmailApp.getUserLabelByName(labelName);
  if (!label) {
    label = GmailApp.createLabel(labelName);
  }
  return label;
}

function parseTargetDates_(raw) {
  if (!raw) {
    return [];
  }
  return raw
    .split(",")
    .map(function (item) {
      return item.trim();
    })
    .filter(function (item) {
      return item.length > 0;
    });
}

function containsAny_(textLower, keywords) {
  for (var i = 0; i < keywords.length; i++) {
    if (textLower.indexOf(keywords[i].toLowerCase()) !== -1) {
      return true;
    }
  }
  return false;
}

function findMatchedKeywords_(textLower, keywords) {
  var hits = [];
  for (var i = 0; i < keywords.length; i++) {
    if (textLower.indexOf(keywords[i].toLowerCase()) !== -1) {
      hits.push(keywords[i]);
    }
  }
  return hits;
}

function extractDates_(text) {
  var raw = [];
  var normalized = [];
  var fullRegex = /(20\d{2})\s*[년年\/\-]\s*(1[0-2]|0?[1-9])\s*[월月\/\-]\s*([12]\d|3[01]|0?[1-9])\s*[일日]?/g;
  var match;

  while ((match = fullRegex.exec(text)) !== null) {
    var rawText = match[0].trim();
    var year = match[1];
    var month = ("0" + match[2]).slice(-2);
    var day = ("0" + match[3]).slice(-2);
    var norm = year + "-" + month + "-" + day;
    if (raw.indexOf(rawText) === -1) {
      raw.push(rawText);
    }
    if (normalized.indexOf(norm) === -1) {
      normalized.push(norm);
    }
  }

  if (raw.length === 0) {
    var mdRegex = /(1[0-2]|0?[1-9])\s*[월月\/]\s*([12]\d|3[01]|0?[1-9])\s*[일日]?/g;
    while ((match = mdRegex.exec(text)) !== null) {
      var mdRaw = match[0].trim();
      if (raw.indexOf(mdRaw) === -1) {
        raw.push(mdRaw);
      }
    }
  }

  return { raw: raw, normalized: normalized };
}

function hasAnyTargetDate_(normalizedDates, targetDates) {
  for (var i = 0; i < normalizedDates.length; i++) {
    if (targetDates.indexOf(normalizedDates[i]) !== -1) {
      return true;
    }
  }
  return false;
}

function extractReservationUrl_(text) {
  var matches = text.match(/https?:\/\/[^\s<>'"\)\]]+/g) || [];
  for (var i = 0; i < matches.length; i++) {
    var url = matches[i].replace(/[.,;)>」』]+$/, "");
    var lower = url.toLowerCase();
    if (lower.indexOf("yadosys.com") !== -1 || lower.indexOf("hottarakashicamp.com") !== -1) {
      return url;
    }
  }
  return DEFAULT_RESERVATION_URL;
}

function translateToKorean_(text) {
  var trimmed = (text || "").trim();
  if (!trimmed) {
    return "";
  }
  try {
    return LanguageApp.translate(trimmed, "", "ko") || trimmed;
  } catch (e) {
    Logger.log("번역 실패(원문 사용): " + e);
    return trimmed;
  }
}

function translateSubjectToKorean_(subject) {
  return translateToKorean_(subject) || "(제목 없음)";
}

function summarizeAndTranslateBody_(body) {
  var raw = (body || "").trim();
  if (!raw) {
    return "";
  }

  if (/<[a-z][\s\S]*>/i.test(raw)) {
    raw = raw
      .replace(/<br\s*\/?>/gi, "\n")
      .replace(/<\/(p|div|tr|li|h[1-6])>/gi, "\n")
      .replace(/<[^>]+>/g, " ")
      .replace(/&nbsp;/gi, " ")
      .replace(/&amp;/gi, "&")
      .replace(/&lt;/gi, "<")
      .replace(/&gt;/gi, ">")
      .replace(/&quot;/gi, '"');
  }

  var footerMarkers = ["■株式会社通", "〒405-0036"];
  for (var f = 0; f < footerMarkers.length; f++) {
    var idx = raw.indexOf(footerMarkers[f]);
    if (idx !== -1) {
      raw = raw.substring(0, idx);
    }
  }

  var skipPatterns = [
    "※本メールは",
    "自動返信メールです",
    "このメールからのお問合せ",
    "返信などはできません",
    "タイムラグが発生",
    "今後とも、ほったらかし",
  ];

  var lines = raw.split(/\r?\n/);
  var cleaned = [];
  for (var i = 0; i < lines.length; i++) {
    var line = lines[i].replace(/[ \t]+/g, " ").trim();
    if (!line) {
      if (cleaned.length > 0 && cleaned[cleaned.length - 1] !== "") {
        cleaned.push("");
      }
      continue;
    }
    if (/^[-_=─━―=*~]{4,}$/.test(line)) {
      continue;
    }
    var shouldSkip = false;
    for (var s = 0; s < skipPatterns.length; s++) {
      if (line.indexOf(skipPatterns[s]) !== -1) {
        shouldSkip = true;
        break;
      }
    }
    if (!shouldSkip) {
      cleaned.push(line);
    }
  }

  var summarySrc = cleaned.join("\n").replace(/\n{3,}/g, "\n\n").trim();
  if (!summarySrc) {
    summarySrc = raw.replace(/\s+/g, " ").trim();
  }
  if (summarySrc.length > 700) {
    summarySrc = summarySrc.substring(0, 697) + "...";
  }

  var translated = translateToKorean_(summarySrc);
  if (translated.length > 800) {
    translated = translated.substring(0, 797) + "...";
  }
  return translated;
}

function buildGeneralMailSlackPayload_(channelId, translatedSubject, dateObj, bodySummary) {
  var subjectText = (translatedSubject || "").trim() || "(제목 없음)";
  var dateStr = Utilities.formatDate(dateObj, Session.getScriptTimeZone(), "yyyy-MM-dd HH:mm:ss");

  var blocks = [
    {
      type: "section",
      text: {
        type: "mrkdwn",
        text: "📩 *홋타라카시 메일 도착*\n" + subjectText + "\n_수신: " + dateStr + "_",
      },
    },
  ];

  if (bodySummary) {
    blocks.push({
      type: "section",
      text: {
        type: "mrkdwn",
        text: "*메일 내용 정리*\n" + bodySummary,
      },
    });
  }

  return {
    channel: channelId,
    text: "📩 [홋타라카시 메일] " + subjectText,
    blocks: blocks,
    unfurl_links: false,
  };
}

function buildVacancySlackPayload_(
  channelId,
  translatedSubject,
  dateObj,
  detectedDates,
  detectedSites,
  reservationUrl,
  bodySummary,
  isPriorityMatch,
  props
) {
  var subjectText = (translatedSubject || "").trim() || "(제목 없음)";
  var datesText = detectedDates.length > 0 ? detectedDates.join(", ") : "메일 본문 확인 필요";
  var sitesText = detectedSites.length > 0 ? detectedSites.join(", ") : "전체 / 본문 확인 필요";
  var dateStr = Utilities.formatDate(dateObj, Session.getScriptTimeZone(), "yyyy-MM-dd HH:mm:ss");
  var headerText = isPriorityMatch
    ? "🔥 [최우선 조건 일치] 홋타라카시 빈자리 알림!"
    : "⛺ 홋타라카시 캠핑장 빈자리 알림!";

  var blocks = [
    {
      type: "header",
      text: {
        type: "plain_text",
        text: headerText,
        emoji: true,
      },
    },
    {
      type: "section",
      fields: [
        { type: "mrkdwn", text: "*번역된 제목*\n" + subjectText },
        { type: "mrkdwn", text: "*감지된 날짜*\n" + datesText },
        { type: "mrkdwn", text: "*감지된 사이트*\n" + sitesText },
        { type: "mrkdwn", text: "*수신 시각*\n" + dateStr },
      ],
    },
    {
      type: "section",
      text: {
        type: "mrkdwn",
        text: "*예약 체크리스트*\n" + BOOKING_GUIDE_TEXT,
      },
    },
  ];

  if (bodySummary) {
    blocks.push({
      type: "section",
      text: {
        type: "mrkdwn",
        text: "*메일 내용 정리*\n" + bodySummary,
      },
    });
  }

  blocks.push({
    type: "section",
    text: {
      type: "mrkdwn",
      text: "*예약 링크*\n<" + reservationUrl + "|방 기준 예약 캘린더 열기> | <" + PLAN_CALENDAR_URL + "|플랜별 캘린더 열기>",
    },
  });

  var actionElements = [
    {
      type: "button",
      text: {
        type: "plain_text",
        text: "예약 페이지 바로가기",
        emoji: true,
      },
      style: "primary",
      url: reservationUrl,
    },
  ];
  if (props) {
    appendControlButtons_(actionElements, props);
  }
  blocks.push({ type: "actions", elements: actionElements });

  return {
    channel: channelId,
    text: (isPriorityMatch ? "🔥 [최우선 빈자리] " : "⛺ [빈자리 알림] ") + subjectText + " | " + reservationUrl,
    blocks: blocks,
    unfurl_links: false,
  };
}

function postToSlack_(botToken, payload) {
  var response = UrlFetchApp.fetch("https://slack.com/api/chat.postMessage", {
    method: "post",
    contentType: "application/json; charset=utf-8",
    headers: {
      Authorization: "Bearer " + botToken,
    },
    payload: JSON.stringify(payload),
    muteHttpExceptions: true,
  });

  var status = response.getResponseCode();
  var text = response.getContentText();
  if (status < 200 || status >= 300) {
    throw new Error("Slack HTTP 오류 (" + status + "): " + text);
  }
  var parsed = JSON.parse(text);
  if (!parsed.ok) {
    throw new Error("Slack API 오류: " + (parsed.error || "unknown_error"));
  }
}
