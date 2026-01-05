const messagesEl = document.getElementById("chatMessages");
const inputEl = document.getElementById("chatInput");
const sendBtn = document.getElementById("sendBtn");
const attachBtn = document.getElementById("attachBtn");
const fileInput = document.getElementById("fileInput");
const attachmentsEl = document.getElementById("attachments");
const voiceBtn = document.getElementById("voiceBtn");
const micLevelEl = document.getElementById("micLevel");
const opiuPreviewBody = document.getElementById("opiuPreviewBody");
const ddsPreviewBody = document.getElementById("ddsPreviewBody");
const opiuDownload = document.getElementById("opiuDownload");
const ddsDownload = document.getElementById("ddsDownload");
const opiuPeriodEl = document.getElementById("opiuPeriod");
const ddsPeriodEl = document.getElementById("ddsPeriod");
const clearChatBtn = document.getElementById("clearChatBtn");
const playgroundMessagesEl = document.getElementById("playgroundMessages");
const playgroundInputEl = document.getElementById("playgroundInput");
const playgroundSendBtn = document.getElementById("playgroundSend");
const playgroundModelEl = document.getElementById("playgroundModel");
const playgroundSystemEl = document.getElementById("playgroundSystem");

let pendingFiles = [];
let playgroundHistory = [];
let mediaRecorder = null;
let audioChunks = [];
let activeStream = null;
let analyser = null;
let audioContext = null;
let levelTimer = null;
let recordTimer = null;
const MAX_RECORD_MS = 120000;

const OPIU_ROWS = [
  { name: "Выручка", code: "10", emphasis: true },
  { name: "Себестоимость реализованных товаров и услуг", code: "11" },
  {
    name: "Валовая прибыль (строка 010 - строка 011)",
    code: "12",
    formula: [{ code: "10", sign: 1 }, { code: "11", sign: -1 }],
    emphasis: true
  },
  { name: "Расходы по реализации", code: "13" },
  { name: "Административные расходы", code: "14" },
  {
    name: "Итого операционная прибыль (убыток) (+/- строк с 10 по 14)",
    code: "20",
    formula: [
      { code: "12", sign: 1 },
      { code: "13", sign: -1 },
      { code: "14", sign: -1 }
    ]
  },
  { name: "Финансовые доходы", code: "21" },
  { name: "Финансовые расходы", code: "22" },
  {
    name:
      "Доля организации в прибыли (убытке) ассоциированных организаций и совместной деятельности, учитываемых по методу долевого участия",
    code: "23"
  },
  { name: "Прочие доходы", code: "24" },
  { name: "Прочие расходы", code: "25" },
  {
    name: "Прибыль (убыток) до налогообложения (+/- строк с 20 по 25)",
    code: "100",
    formula: [
      { code: "20", sign: 1 },
      { code: "21", sign: 1 },
      { code: "22", sign: -1 },
      { code: "23", sign: 1 },
      { code: "24", sign: 1 },
      { code: "25", sign: -1 }
    ],
    emphasis: true
  },
  { name: "Расходы (-) доходы (+) по подоходному налогу", code: "101" },
  {
    name:
      "Прибыль (убыток) после налогообложения от продолжающейся деятельности (строка 100 + строка 101)",
    code: "200",
    formula: [{ code: "100", sign: 1 }, { code: "101", sign: -1 }]
  },
  {
    name: "Прибыль (убыток) после налогообложения от прекращенной деятельности",
    code: "201"
  },
  {
    name: "Прибыль за год (строка 200 + строка 201) относимая на:",
    code: "300",
    formula: [{ code: "200", sign: 1 }, { code: "201", sign: 1 }]
  },
  { name: "собственников материнской организации", code: "" },
  { name: "долю неконтролирующих собственников", code: "" },
  {
    name: "Прочий совокупный доход, всего (сумма 420 и 440):",
    code: "400",
    formula: [
      { code: "410", sign: 1 },
      { code: "411", sign: 1 },
      { code: "412", sign: 1 },
      { code: "413", sign: 1 },
      { code: "414", sign: 1 },
      { code: "415", sign: 1 },
      { code: "416", sign: 1 },
      { code: "417", sign: 1 },
      { code: "418", sign: 1 },
      { code: "420", sign: 1 },
      { code: "431", sign: 1 },
      { code: "432", sign: 1 },
      { code: "433", sign: 1 },
      { code: "434", sign: 1 },
      { code: "435", sign: 1 },
      { code: "440", sign: 1 }
    ]
  },
  { name: "в том числе:", code: "" },
  {
    name:
      "переоценка долговых финансовых инструментов, оцениваемых по справедливой стоимости через прочий совокупный доход",
    code: "410"
  },
  {
    name:
      "доля в прочем совокупном доходе (убытке) ассоциированных организаций и совместной деятельности, учитываемых по методу долевого участия",
    code: "411"
  },
  {
    name: "эффект изменения в ставке подоходного налога на отсроченный налог",
    code: "412"
  },
  { name: "Хеджирование денежных потоков", code: "413" },
  { name: "курсовая разница по инвестициям в зарубежные организации", code: "414" },
  { name: "хеджирование чистых инвестиций в зарубежные операции", code: "415" },
  { name: "прочие компоненты прочего совокупного дохода", code: "416" },
  { name: "корректировка при реклассификации в составе прибыли (убытка)", code: "417" },
  { name: "налоговый эффект компонентов прочей совокупной прибыли", code: "418" },
  {
    name:
      "Итог прочий совокупный доход подлежащий реклассификации в доходы или расходы в последующие периоды (за вычетом налога на прибыль) (сумма строк с 410 по 418)",
    code: "420",
    formula: [
      { code: "410", sign: 1 },
      { code: "411", sign: 1 },
      { code: "412", sign: 1 },
      { code: "413", sign: 1 },
      { code: "414", sign: 1 },
      { code: "415", sign: 1 },
      { code: "416", sign: 1 },
      { code: "417", sign: 1 },
      { code: "418", sign: 1 }
    ]
  },
  { name: "переоценка основных средств и нематериальных активов", code: "431" },
  {
    name:
      "доля в прочем совокупном доходе (убытке) ассоциированных организаций и совместной деятельности, учитываемых по методу долевого участия",
    code: "432"
  },
  { name: "актуарные прибыли (убытки) по пенсионным обязательствам", code: "433" },
  { name: "налоговый эффект компонентов прочего совокупного дохода", code: "434" },
  {
    name:
      "переоценка долевых финансовых инструментов, оцениваемых по справедливой стоимости через прочий совокупный доход",
    code: "435"
  },
  {
    name:
      "Итог прочий совокупный доход, не подлежащий реклассификации в доходы или расходы в последующие периоды (за вычетом налога на прибыль) (сумма строк с 431 по 435)",
    code: "440",
    formula: [
      { code: "431", sign: 1 },
      { code: "432", sign: 1 },
      { code: "433", sign: 1 },
      { code: "434", sign: 1 },
      { code: "435", sign: 1 }
    ]
  },
  {
    name: "Общий совокупный доход (строка 300+строка 400)",
    code: "500",
    formula: [{ code: "300", sign: 1 }, { code: "400", sign: 1 }],
    emphasis: true,
    highlight: true
  }
];

const DDS_ROWS = [
  {
    name: "I. Движение денежных средств от операционной деятельности",
    code: "",
    emphasis: true
  },
  {
    name: "1. Поступление денежных средств, всего (сумма строк с 011 по 016)",
    code: "10",
    formula: [
      { code: "11", sign: 1 },
      { code: "12", sign: 1 },
      { code: "13", sign: 1 },
      { code: "14", sign: 1 },
      { code: "15", sign: 1 },
      { code: "16", sign: 1 }
    ]
  },
  { name: "в том числе:", code: "" },
  { name: "реализация товаров и услуг", code: "11" },
  { name: "прочая выручка", code: "12" },
  { name: "авансы, полученные от покупателей, заказчиков", code: "13" },
  { name: "поступления по договорам страхования", code: "14" },
  { name: "полученные вознаграждения", code: "15" },
  { name: "прочие поступления", code: "16" },
  {
    name: "2. Выбытие денежных средств, всего (сумма строк с 021 по 027)",
    code: "20",
    formula: [
      { code: "21", sign: 1 },
      { code: "22", sign: 1 },
      { code: "23", sign: 1 },
      { code: "24", sign: 1 },
      { code: "25", sign: 1 },
      { code: "26", sign: 1 },
      { code: "27", sign: 1 }
    ]
  },
  { name: "в том числе:", code: "" },
  { name: "платежи поставщикам за товары и услуги", code: "21" },
  { name: "авансы, выданные поставщикам товаров и услуг", code: "22" },
  { name: "выплаты по оплате труда", code: "23" },
  { name: "выплата вознаграждения", code: "24" },
  { name: "выплаты по договорам страхования", code: "25" },
  { name: "подоходный налог и другие платежи в бюджет", code: "26" },
  { name: "прочие выплаты", code: "27" },
  {
    name: "3. Чистая сумма денежных средств от операционной деятельности (строка 010 - строка 020)",
    code: "30",
    formula: [{ code: "10", sign: 1 }, { code: "20", sign: -1 }],
    emphasis: true
  },
  {
    name: "II. Движение денежных средств от инвестиционной деятельности",
    code: "",
    emphasis: true
  },
  {
    name: "1. Поступление денежных средств, всего (сумма строк с 041 по 051)",
    code: "40",
    formula: [
      { code: "41", sign: 1 },
      { code: "42", sign: 1 },
      { code: "43", sign: 1 },
      { code: "44", sign: 1 },
      { code: "45", sign: 1 },
      { code: "46", sign: 1 },
      { code: "47", sign: 1 },
      { code: "48", sign: 1 },
      { code: "49", sign: 1 },
      { code: "50", sign: 1 },
      { code: "51", sign: 1 }
    ]
  },
  { name: "в том числе:", code: "" },
  { name: "реализация основных средств", code: "41" },
  { name: "реализация нематериальных активов", code: "42" },
  { name: "реализация других долгосрочных активов", code: "43" },
  {
    name:
      "реализация долевых инструментов других организаций (кроме дочерних) и долей участия в совместном предпринимательстве",
    code: "44"
  },
  { name: "реализация долговых инструментов других организаций", code: "45" },
  { name: "возмещение при потере контроля над дочерними организациями", code: "46" },
  { name: "реализация прочих финансовых активов", code: "47" },
  { name: "фьючерсные и форвардные контракты, опционы и свопы", code: "48" },
  { name: "полученные дивиденды", code: "49" },
  { name: "полученные вознаграждения", code: "50" },
  { name: "прочие поступления", code: "51" },
  {
    name: "2. Выбытие денежных средств, всего (сумма строк с 061 по 071)",
    code: "60",
    formula: [
      { code: "61", sign: 1 },
      { code: "62", sign: 1 },
      { code: "63", sign: 1 },
      { code: "64", sign: 1 },
      { code: "65", sign: 1 },
      { code: "66", sign: 1 },
      { code: "67", sign: 1 },
      { code: "68", sign: 1 },
      { code: "69", sign: 1 },
      { code: "70", sign: 1 },
      { code: "71", sign: 1 }
    ]
  },
  { name: "в том числе:", code: "" },
  { name: "приобретение основных средств", code: "61" },
  { name: "приобретение нематериальных активов", code: "62" },
  { name: "приобретение других долгосрочных активов", code: "63" },
  {
    name:
      "приобретение долевых инструментов других организаций (кроме дочерних) и долей участия в совместном предпринимательстве",
    code: "64"
  },
  { name: "приобретение долговых инструментов других организаций", code: "65" },
  { name: "приобретение контроля над дочерними организациями", code: "66" },
  { name: "приобретение прочих финансовых активов", code: "67" },
  { name: "предоставление займов", code: "68" },
  { name: "фьючерсные и форвардные контракты, опционы и свопы", code: "69" },
  { name: "инвестиции в ассоциированные и дочерние организации", code: "70" },
  { name: "прочие выплаты", code: "71" },
  {
    name: "3. Чистая сумма денежных средств от инвестиционной деятельности (строка 040 - строка 060)",
    code: "80",
    formula: [{ code: "40", sign: 1 }, { code: "60", sign: -1 }],
    emphasis: true
  },
  {
    name: "III. Движение денежных средств от финансовой деятельности",
    code: "",
    emphasis: true
  },
  {
    name: "1. Поступление денежных средств, всего (сумма строк с 091 по 094)",
    code: "90",
    formula: [
      { code: "91", sign: 1 },
      { code: "92", sign: 1 },
      { code: "93", sign: 1 },
      { code: "94", sign: 1 }
    ]
  },
  { name: "в том числе:", code: "" },
  { name: "эмиссия акций и других финансовых инструментов", code: "91" },
  { name: "получение займов", code: "92" },
  { name: "полученные вознаграждения", code: "93" },
  { name: "прочие поступления", code: "94" },
  {
    name: "2. Выбытие денежных средств, всего (сумма строк с 101 по 105)",
    code: "100",
    formula: [
      { code: "101", sign: 1 },
      { code: "102", sign: 1 },
      { code: "103", sign: 1 },
      { code: "104", sign: 1 },
      { code: "105", sign: 1 }
    ]
  },
  { name: "в том числе:", code: "" },
  { name: "погашение займов", code: "101" },
  { name: "выплата вознаграждения", code: "102" },
  { name: "выплата дивидендов", code: "103" },
  { name: "выплаты собственникам по акциям организации", code: "104" },
  { name: "прочие выбытия", code: "105" },
  {
    name: "3. Чистая сумма денежных средств от финансовой деятельности (строка 090 - строка 100)",
    code: "110",
    formula: [{ code: "90", sign: 1 }, { code: "100", sign: -1 }],
    emphasis: true
  },
  { name: "4. Влияние обменных курсов валют к тенге", code: "120" },
  {
    name: "5. Влияние изменения балансовой стоимости денежных средств и их эквивалентов",
    code: "130"
  },
  {
    name:
      "6. Увеличение +/- уменьшение денежных средств (строка 030 +/- строка 080 +/- строка 110 +/- строка 120 +/- строка 130)",
    code: "140",
    formula: [
      { code: "30", sign: 1 },
      { code: "80", sign: 1 },
      { code: "110", sign: 1 },
      { code: "120", sign: 1 },
      { code: "130", sign: 1 }
    ],
    emphasis: true
  },
  { name: "7. Денежные средства и их эквиваленты на начало отчетного периода", code: "150" },
  {
    name: "8. Денежные средства и их эквиваленты на конец отчетного периода (строка 150 + строка 140)",
    code: "160",
    formula: [{ code: "150", sign: 1 }, { code: "140", sign: 1 }],
    emphasis: true,
    highlight: true
  }
];

function addMessage(role, text, downloads) {
  const wrapper = document.createElement("div");
  wrapper.className = `chat-bubble ${role}`;

  const messageText = document.createElement("div");
  messageText.className = "chat-text";
  messageText.innerHTML = renderMessageText(text);
  wrapper.appendChild(messageText);

  if (downloads && (downloads.opiu || downloads.dds)) {
    const links = document.createElement("div");
    links.className = "chat-links";
    if (downloads.opiu) {
      const opiu = document.createElement("a");
      opiu.href = downloads.opiu;
      opiu.textContent = "Скачать ОПИУ";
      opiu.className = "link-btn";
      links.appendChild(opiu);
    }
    if (downloads.dds) {
      const dds = document.createElement("a");
      dds.href = downloads.dds;
      dds.textContent = "Скачать ДДС";
      dds.className = "link-btn";
      links.appendChild(dds);
    }
    wrapper.appendChild(links);
  }

  messagesEl.appendChild(wrapper);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function addPlaygroundMessage(role, text) {
  if (!playgroundMessagesEl) {
    return;
  }
  const wrapper = document.createElement("div");
  wrapper.className = `chat-bubble ${role}`;

  const messageText = document.createElement("div");
  messageText.className = "chat-text";
  messageText.innerHTML = renderMessageText(text);
  wrapper.appendChild(messageText);

  playgroundMessagesEl.appendChild(wrapper);
  playgroundMessagesEl.scrollTop = playgroundMessagesEl.scrollHeight;
}

function renderMessageText(text) {
  const safe = String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
  return safe.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br />");
}

function formatAmount(value) {
  if (typeof value !== "number" || Number.isNaN(value)) {
    return "0";
  }
  return new Intl.NumberFormat("ru-RU", {
    maximumFractionDigits: 2
  }).format(value);
}

function renderPreviewRows(bodyEl, rows, amountByCode) {
  bodyEl.innerHTML = "";
  rows.forEach((item) => {
    const row = document.createElement("tr");
    if (item.emphasis) {
      row.classList.add("row-emphasis");
    }
    if (item.highlight) {
      row.classList.add("row-highlight");
    }
    const nameCell = document.createElement("td");
    const codeCell = document.createElement("td");
    const amountCell = document.createElement("td");
    nameCell.textContent = item.name || "";
    codeCell.textContent = item.code || "";
    const amount = item.code ? amountByCode[item.code] ?? 0 : 0;
    amountCell.textContent = formatAmount(amount);
    row.appendChild(nameCell);
    row.appendChild(codeCell);
    row.appendChild(amountCell);
    bodyEl.appendChild(row);
  });
}

function buildAmountMap(items) {
  const map = {};
  (items || []).forEach((item) => {
    if (item && item.name) {
      map[item.name] = typeof item.amount === "number" ? item.amount : Number(item.amount) || 0;
    }
  });
  return map;
}

function buildAmountByCode(rows, amountMap) {
  const amountByCode = {};
  rows.forEach((row) => {
    if (!row.code || row.formula) {
      return;
    }
    amountByCode[row.code] = amountMap[row.name] ?? 0;
  });
  rows.forEach((row) => {
    if (!row.code || !row.formula) {
      return;
    }
    let total = 0;
    row.formula.forEach((part) => {
      total += (amountByCode[part.code] ?? 0) * (part.sign || 1);
    });
    amountByCode[row.code] = total;
  });
  return amountByCode;
}

function setPeriodValue(element, value) {
  if (!element) {
    return;
  }
  element.textContent = value || "";
  element.classList.toggle("empty", !value);
}

function setDownloadLinks(downloads) {
  if (!downloads) {
    opiuDownload.classList.add("disabled");
    ddsDownload.classList.add("disabled");
    opiuDownload.removeAttribute("href");
    ddsDownload.removeAttribute("href");
    return;
  }
  if (downloads.opiu) {
    opiuDownload.classList.remove("disabled");
    opiuDownload.href = downloads.opiu;
  } else {
    opiuDownload.classList.add("disabled");
    opiuDownload.removeAttribute("href");
  }
  if (downloads.dds) {
    ddsDownload.classList.remove("disabled");
    ddsDownload.href = downloads.dds;
  } else {
    ddsDownload.classList.add("disabled");
    ddsDownload.removeAttribute("href");
  }
}

function renderReportTables(opiuItems, ddsItems) {
  const opiuMap = buildAmountMap(opiuItems);
  const ddsMap = buildAmountMap(ddsItems);
  const opiuByCode = buildAmountByCode(OPIU_ROWS, opiuMap);
  const ddsByCode = buildAmountByCode(DDS_ROWS, ddsMap);
  renderPreviewRows(opiuPreviewBody, OPIU_ROWS, opiuByCode);
  renderPreviewRows(ddsPreviewBody, DDS_ROWS, ddsByCode);
}

function extractReportId(downloadUrl) {
  if (!downloadUrl) {
    return null;
  }
  const match = downloadUrl.match(/\/api\/reports\/download\/(\d+)\//);
  return match ? Number(match[1]) : null;
}

async function loadReportPreview(reportId, downloads) {
  if (!reportId) {
    return;
  }
  const response = await fetch(`/api/reports/preview?report_id=${reportId}`);
  if (!response.ok) {
    return;
  }
  const data = await response.json();
  renderReportTables(data.opiu || [], data.dds || []);
  setDownloadLinks(downloads);
}

async function loadCurrentPreview() {
  const response = await fetch("/api/reports/current");
  if (!response.ok) {
    return;
  }
  const data = await response.json();
  renderReportTables(data.opiu || [], data.dds || []);
}

async function loadLatestReport() {
  const response = await fetch("/api/reports/latest");
  if (!response.ok) {
    return;
  }
  const report = await response.json();
  if (!report || !report.id) {
    return;
  }
  const downloads = {
    opiu: `/api/reports/download/${report.id}/opiu`,
    dds: `/api/reports/download/${report.id}/dds`
  };
  await loadReportPreview(report.id, downloads);
}

async function loadPeriodFromSummary() {
  const response = await fetch("/api/summary");
  if (!response.ok) {
    return;
  }
  const data = await response.json();
  const period = data?.period || "";
  setPeriodValue(opiuPeriodEl, period);
  setPeriodValue(ddsPeriodEl, period);
}

async function loadPlaygroundDefaults() {
  if (!playgroundModelEl || !playgroundSystemEl) {
    return;
  }
  const response = await fetch("/api/playground/defaults");
  if (!response.ok) {
    return;
  }
  const data = await response.json();
  if (data.model) {
    playgroundModelEl.value = data.model;
  }
  if (typeof data.system_prompt === "string") {
    playgroundSystemEl.value = data.system_prompt;
  }
}

async function sendPlaygroundMessage() {
  if (!playgroundInputEl || !playgroundSendBtn) {
    return;
  }
  const text = playgroundInputEl.value.trim();
  if (!text) {
    return;
  }

  const history = playgroundHistory.slice();
  playgroundHistory.push({ role: "user", content: text });
  addPlaygroundMessage("user", text);
  playgroundInputEl.value = "";

  playgroundSendBtn.disabled = true;
  try {
    const response = await fetch("/api/playground/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        model: playgroundModelEl ? playgroundModelEl.value.trim() || null : null,
        system_prompt: playgroundSystemEl ? playgroundSystemEl.value : null,
        history
      })
    });
    if (!response.ok) {
      addPlaygroundMessage("assistant", "Не удалось связаться с сервером.");
      return;
    }
    const data = await response.json();
    const reply = data.reply || "Нет ответа.";
    playgroundHistory.push({ role: "assistant", content: reply });
    addPlaygroundMessage("assistant", reply);
  } finally {
    playgroundSendBtn.disabled = false;
  }
}

function renderAttachments() {
  if (!pendingFiles.length) {
    attachmentsEl.textContent = "";
    return;
  }
  const names = pendingFiles.map((file) => file.name).join(", ");
  attachmentsEl.textContent = `Прикреплено: ${names}`;
}

function setVoiceState(isRecording) {
  if (!voiceBtn) {
    return;
  }
  voiceBtn.classList.toggle("recording", isRecording);
  voiceBtn.innerHTML = isRecording ? renderStopIcon() : renderMicIcon();
}

function renderMicIcon() {
  return `
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path fill="currentColor" d="M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-2.08A7 7 0 0 0 19 12h-2z"/>
    </svg>
  `;
}

function renderStopIcon() {
  return `
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path fill="currentColor" d="M6 6h12v12H6z"/>
    </svg>
  `;
}

async function pickBestMicDevice() {
  if (!navigator.mediaDevices?.enumerateDevices) {
    return null;
  }
  let devices = await navigator.mediaDevices.enumerateDevices();
  const hasLabels = devices.some((d) => d.label);
  if (!hasLabels) {
    try {
      const probe = await navigator.mediaDevices.getUserMedia({ audio: true });
      probe.getTracks().forEach((track) => track.stop());
      devices = await navigator.mediaDevices.enumerateDevices();
    } catch {
      return null;
    }
  }
  const inputs = devices.filter((d) => d.kind === "audioinput");
  if (!inputs.length) {
    return null;
  }
  const saved = localStorage.getItem("micDeviceId");
  if (saved && inputs.some((d) => d.deviceId === saved)) {
    return saved;
  }
  let bestId = null;
  let bestScore = 0;
  for (const device of inputs) {
    const score = await measureMicLevel(device.deviceId);
    if (score > bestScore) {
      bestScore = score;
      bestId = device.deviceId;
    }
  }
  if (bestId) {
    localStorage.setItem("micDeviceId", bestId);
  }
  return bestId;
}

async function measureMicLevel(deviceId) {
  let stream = null;
  let ctx = null;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { deviceId: { exact: deviceId } }
    });
    ctx = new AudioContext();
    const analyserNode = ctx.createAnalyser();
    analyserNode.fftSize = 512;
    const source = ctx.createMediaStreamSource(stream);
    source.connect(analyserNode);
    const data = new Float32Array(analyserNode.fftSize);
    let maxRms = 0;
    const start = performance.now();
    while (performance.now() - start < 350) {
      analyserNode.getFloatTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) {
        sum += data[i] * data[i];
      }
      const rms = Math.sqrt(sum / data.length);
      if (rms > maxRms) {
        maxRms = rms;
      }
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
    return maxRms;
  } catch {
    return 0;
  } finally {
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
    }
    if (ctx) {
      ctx.close();
    }
  }
}

function startLevelMonitor(stream) {
  if (!micLevelEl) {
    return;
  }
  stopLevelMonitor();
  audioContext = new AudioContext();
  analyser = audioContext.createAnalyser();
  analyser.fftSize = 512;
  const source = audioContext.createMediaStreamSource(stream);
  source.connect(analyser);
  const data = new Float32Array(analyser.fftSize);
  levelTimer = setInterval(() => {
    analyser.getFloatTimeDomainData(data);
    let sum = 0;
    for (let i = 0; i < data.length; i++) {
      sum += data[i] * data[i];
    }
    const rms = Math.sqrt(sum / data.length);
    micLevelEl.classList.toggle("active", rms > 0.01);
  }, 200);
}

function stopLevelMonitor() {
  if (levelTimer) {
    clearInterval(levelTimer);
    levelTimer = null;
  }
  if (audioContext) {
    audioContext.close();
    audioContext = null;
  }
  analyser = null;
  if (micLevelEl) {
    micLevelEl.classList.remove("active");
  }
}

async function sendAudioForTranscription(blob) {
  const formData = new FormData();
  formData.append("file", blob, "voice.webm");
  formData.append("language", "ru");
  const response = await fetch("/api/transcribe", { method: "POST", body: formData });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || "Не удалось распознать речь.");
  }
  const data = await response.json();
  return data.text || "";
}

async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia) {
    addMessage("assistant", "Браузер не поддерживает аудиоввод.");
    return;
  }
  const selectedId = await pickBestMicDevice();
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      deviceId: selectedId ? { exact: selectedId } : undefined,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true
    }
  });
  activeStream = stream;
  const tracks = stream.getAudioTracks();
  if (!tracks.length) {
    addMessage("assistant", "Микрофон не найден.");
    return;
  }
  audioChunks = [];
  const preferredMime = "audio/webm;codecs=opus";
  const options = MediaRecorder.isTypeSupported(preferredMime)
    ? { mimeType: preferredMime }
    : {};
  if (!options.mimeType) {
    console.warn("MediaRecorder mimeType not supported, using default.");
  }
  mediaRecorder = new MediaRecorder(stream, options);
  startLevelMonitor(stream);
  mediaRecorder.ondataavailable = (event) => {
    if (event.data && event.data.size > 0) {
      audioChunks.push(event.data);
    }
  };
  mediaRecorder.onstop = async () => {
    const blob = new Blob(audioChunks, { type: "audio/webm" });
    stream.getTracks().forEach((track) => track.stop());
    activeStream = null;
    stopLevelMonitor();
    setVoiceState(false);
    if (blob.size < 8000) {
      addMessage("assistant", "Запись слишком короткая. Нажмите Mic и скажите фразу целиком.");
      return;
    }
    try {
      const text = await sendAudioForTranscription(blob);
      if (text) {
        inputEl.value = text;
        inputEl.focus();
      }
    } catch (err) {
      addMessage("assistant", err.message || "Не удалось распознать речь.");
    }
  };
  mediaRecorder.start();
  recordTimer = setTimeout(() => {
    if (mediaRecorder && mediaRecorder.state === "recording") {
      stopRecording();
    }
  }, MAX_RECORD_MS);
  setVoiceState(true);
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state !== "inactive") {
    mediaRecorder.stop();
  }
  if (recordTimer) {
    clearTimeout(recordTimer);
    recordTimer = null;
  }
}

async function uploadFiles(files) {
  const fileIds = [];
  for (const file of files) {
    const formData = new FormData();
    formData.append("file", file);
    const response = await fetch("/api/upload", { method: "POST", body: formData });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || error.error || "Не удалось загрузить файл");
    }
    const data = await response.json();
    fileIds.push(data.file_id);
  }
  return fileIds;
}

async function sendMessage() {
  const text = inputEl.value.trim();
  if (!text && pendingFiles.length === 0) {
    return;
  }

  if (text) {
    addMessage("user", text);
  }

  inputEl.value = "";

  let fileIds = [];
  if (pendingFiles.length > 0) {
    addMessage("assistant", "Загружаю файлы...");
    try {
      fileIds = await uploadFiles(pendingFiles);
    } catch (err) {
      addMessage("assistant", err.message || "Не удалось загрузить файлы.");
      return;
    } finally {
      pendingFiles = [];
      renderAttachments();
      fileInput.value = "";
    }
  }

  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: text || null, files: fileIds })
  });

  if (!response.ok) {
    addMessage("assistant", "Не удалось связаться с сервером.");
    return;
  }

  const data = await response.json();
  addMessage("assistant", data.reply || "Готово.", data.downloads);
  if (data.downloads) {
    const reportId = extractReportId(data.downloads.opiu || data.downloads.dds);
    if (reportId) {
      await loadReportPreview(reportId, data.downloads);
    }
    setDownloadLinks(data.downloads);
  }
  await loadCurrentPreview();
  await loadPeriodFromSummary();
}

async function clearChatHistory() {
  if (clearChatBtn) {
    clearChatBtn.disabled = true;
  }
  try {
    const response = await fetch("/api/chat/clear", { method: "POST" });
    if (!response.ok) {
      addMessage("assistant", "Не удалось очистить историю.");
      return;
    }
    messagesEl.innerHTML = "";
    pendingFiles = [];
    renderAttachments();
    fileInput.value = "";
    renderReportTables([], []);
    setDownloadLinks(null);
    setPeriodValue(opiuPeriodEl, "");
    setPeriodValue(ddsPeriodEl, "");
  } finally {
    if (clearChatBtn) {
      clearChatBtn.disabled = false;
    }
  }
}

async function resetSessionOnLoad() {
  await fetch("/api/chat/clear", { method: "POST" }).catch(() => null);
  renderReportTables([], []);
  setDownloadLinks(null);
  setPeriodValue(opiuPeriodEl, "");
  setPeriodValue(ddsPeriodEl, "");
}

playgroundSendBtn?.addEventListener("click", sendPlaygroundMessage);
playgroundInputEl?.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    sendPlaygroundMessage();
  }
});

attachBtn.addEventListener("click", () => {
  fileInput.click();
});

fileInput.addEventListener("change", () => {
  pendingFiles = Array.from(fileInput.files || []);
  renderAttachments();
});

voiceBtn?.addEventListener("click", () => {
  if (mediaRecorder && mediaRecorder.state === "recording") {
    stopRecording();
  } else {
    startRecording();
  }
});

sendBtn.addEventListener("click", sendMessage);
inputEl.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    sendMessage();
  }
});
clearChatBtn?.addEventListener("click", clearChatHistory);

async function bootstrapChat() {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: null })
  });
  if (!response.ok) {
    addMessage("assistant", "Не удалось запустить чат.");
    return;
  }
  const data = await response.json();
  addMessage("assistant", data.reply || "Привет!");
}

async function initApp() {
  await resetSessionOnLoad();
  setVoiceState(false);
  bootstrapChat();
  renderReportTables([], []);
  setDownloadLinks(null);
  setPeriodValue(opiuPeriodEl, "");
  setPeriodValue(ddsPeriodEl, "");
  await loadCurrentPreview();
  await loadPeriodFromSummary();
  loadPlaygroundDefaults();
}

initApp();
