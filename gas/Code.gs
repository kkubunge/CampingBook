/**
 * CampingBook - 홋타라카시 캠핑장 공식 빈자리 메일 -> Slack 즉시 알림 (Google Apps Script)
 *
 * [필수 스크립트 속성 (Script Properties)]
 *   - SLACK_BOT_TOKEN  : AlramBot Bot User OAuth Token (xoxb-...)
 *   - SLACK_CHANNEL_ID : 알림을 받을 Slack 사용자 ID 또는 채널 ID (예: U01UUJKEJ6Q)
 *
 * [선택 스크립트 속성]
 *   - TARGET_DATES     : 특정 날짜만 받고 싶을 때 쉼표로 구분해 입력 (예: 2026-12-20,2026-12-26)
 */

var NOTIFIED_LABEL_NAME = "CampingBook_Notified";
var NOTIFIED_IDS_PROPERTY = "NOTIFIED_MESSAGE_IDS";
var MAX_STORED_MESSAGE_IDS = 200;
var DEFAULT_RESERVATION_URL =
  "https://www3.yadosys.com/reserve/ja/room/calendar/147/ehejfcebejdheigbgihfgpdn/all";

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
];

var EXCLUDE_KEYWORDS = [
  "登録完了",
  "登録を受け付け",
  "ご予約ありがとう",
  "予約完了",
  "キャンセル完了",
  "解除完了",
];

var SITE_KEYWORDS = [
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
 * 1분 주기 트리거를 자동으로 등록한다. (최초 1회만 수동 실행)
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
 * 실제 빈자리 알림 카드(날짜/사이트/예약 버튼 포함) 포맷을 Slack으로 미리 테스트한다.
 */
function testSampleVacancyAlert() {
  var props = getSlackProperties_();
  var sampleBody =
    "ほったらかしキャンプ場 空室お知らせサービスをご利用いただきありがとうございます。\n\n" +
    "ご登録いただいた日程に空室が出ましたのでお知らせいたします。\n" +
    "宿泊日：2026年12月20日(日)\n" +
    "対象サイト：ダイノジサイト / ぼっちサイト\n\n" +
    DEFAULT_RESERVATION_URL;

  var datesInfo = extractDates_(sampleBody);
  var sites = findMatchedKeywords_(sampleBody.toLowerCase(), SITE_KEYWORDS);
  var payload = buildVacancySlackPayload_(
    props.channelId,
    "【ほったらかしキャンプ場】空室お知らせ通知 (테스트)",
    new Date(),
    sampleBody,
    datesInfo.raw,
    sites,
    DEFAULT_RESERVATION_URL
  );
  postToSlack_(props.botToken, payload);
  Logger.log("샘플 빈자리 알림 카드 테스트 전송 완료");
}

/**
 * 최근 1일 이내 Gmail을 조회하여 신규 빈자리 알림 메일이 있으면 Slack으로 전송한다.
 * 동일 제목 스레드에 후속 메일이 묶여도 개별 메시지 ID 기준으로 누락 없이 감지한다.
 */
function checkCampingVacancyEmails() {
  var props = getSlackProperties_();
  var notifiedLabel = getOrCreateLabel_(NOTIFIED_LABEL_NAME);
  var targetDates = parseTargetDates_(props.targetDatesRaw);
  var notifiedIds = loadNotifiedMessageIds_();
  var notifiedMap = {};
  for (var k = 0; k < notifiedIds.length; k++) {
    notifiedMap[notifiedIds[k]] = true;
  }

  var query = '(from:yadosys.com OR "ほったらかし" OR "hottarakashi") newer_than:1d';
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
      var body = msg.getPlainBody() || "";
      var combined = subject + "\n" + body;
      var combinedLower = (sender + "\n" + combined).toLowerCase();

      if (!containsAny_(combinedLower, CAMPGROUND_KEYWORDS)) {
        continue;
      }
      if (containsAny_(combinedLower, EXCLUDE_KEYWORDS)) {
        continue;
      }
      if (!containsAny_(combinedLower, VACANCY_KEYWORDS)) {
        continue;
      }

      var datesInfo = extractDates_(combined);
      if (targetDates.length > 0 && !hasAnyTargetDate_(datesInfo.normalized, targetDates)) {
        continue;
      }

      var sites = findMatchedKeywords_(combinedLower, SITE_KEYWORDS);
      var reservationUrl = extractReservationUrl_(combined);
      var payload = buildVacancySlackPayload_(
        props.channelId,
        subject,
        msg.getDate(),
        body,
        datesInfo.raw,
        sites,
        reservationUrl
      );

      postToSlack_(props.botToken, payload);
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
  Logger.log("조회 스레드: " + threads.length + "건, 신규 알림 발송: " + sentCount + "건");
}

function getSlackProperties_() {
  var scriptProps = PropertiesService.getScriptProperties();
  var botToken = (scriptProps.getProperty("SLACK_BOT_TOKEN") || "").trim();
  var channelId = (scriptProps.getProperty("SLACK_CHANNEL_ID") || "").trim();
  var targetDatesRaw = (scriptProps.getProperty("TARGET_DATES") || "").trim();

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
  };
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

function buildVacancySlackPayload_(
  channelId,
  subject,
  dateObj,
  body,
  detectedDates,
  detectedSites,
  reservationUrl
) {
  var datesText = detectedDates.length > 0 ? detectedDates.join(", ") : "메일 본문 확인 필요";
  var sitesText = detectedSites.length > 0 ? detectedSites.join(", ") : "전체 / 본문 확인 필요";
  var dateStr = Utilities.formatDate(dateObj, Session.getScriptTimeZone(), "yyyy-MM-dd HH:mm:ss");
  var preview = (body || "").trim();
  if (preview.length > 500) {
    preview = preview.substring(0, 497) + "...";
  }

  var blocks = [
    {
      type: "header",
      text: {
        type: "plain_text",
        text: "⛺ 홋타라카시 캠핑장 빈자리 알림!",
        emoji: true,
      },
    },
    {
      type: "section",
      fields: [
        { type: "mrkdwn", text: "*감지된 날짜*\n" + datesText },
        { type: "mrkdwn", text: "*감지된 사이트*\n" + sitesText },
        { type: "mrkdwn", text: "*메일 제목*\n" + (subject || "(제목 없음)") },
        { type: "mrkdwn", text: "*수신 시각*\n" + dateStr },
      ],
    },
  ];

  if (preview) {
    blocks.push({
      type: "section",
      text: {
        type: "mrkdwn",
        text: "*메일 본문 요약*\n```" + preview + "```",
      },
    });
  }

  blocks.push({
    type: "actions",
    elements: [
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
    ],
  });

  return {
    channel: channelId,
    text: "[캠핑 빈자리 알림] 홋타라카시 캠핑장 | 날짜: " + datesText + " | 사이트: " + sitesText,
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
