// Ascend C compiler extensions and public API names.
// Provenance: Ascend C Toolkit 1.4.6 and public asc-devkit headers at
// 28e7aba2f62e0940e4240442fa3acb794ae4e4d2 (CANN 9.1 beta).
// The VS Code extension maps .asc/.cce to C++; API intelligence comes from these headers.

export const ASCEND_C_KEYWORDS = Object.freeze([
  "__aicore__",
  "__biasbuf__",
  "__ca__",
  "__cb__",
  "__cc__",
  "__cbuf__",
  "__fbuf__",
  "__global__",
  "__gm__",
  "__in_pipe__",
  "__inout_pipe__",
  "__local_mem__",
  "__out_pipe__",
  "__simd_callee__",
  "__simt_callee__",
  "__ssbuf__",
  "__sync_alias__",
  "__sync_noalias__",
  "__ubuf__",
]);

export const ASCEND_C_TYPES = Object.freeze([
  "AippParams",
  "BinaryRepeatParams",
  "BrcbRepeatParams",
  "DataCopyEnhancedParams",
  "DataCopyExtParams",
  "DataCopyPadExtParams",
  "DataCopyPadParams",
  "DataCopyParams",
  "DataFormat",
  "GlobalTensor",
  "LocalTensor",
  "LoadData2DParams",
  "LoadData3DParamsV1",
  "LoadData3DParamsV2",
  "MmadParams",
  "Nd2NzParams",
  "Nd2NzParamsV2",
  "NdDmaConfig",
  "ShapeInfo",
  "TBuf",
  "TEventID",
  "TPipe",
  "TPosition",
  "TQue",
  "TQueBind",
  "TQueConfig",
  "TQueSync",
  "UnaryRepeatParams",
]);

export const ASCEND_C_FUNCTIONS = Object.freeze([
  "Abs",
  "Add",
  "Adds",
  "AtomicAdd",
  "AtomicCas",
  "AtomicExch",
  "AtomicMax",
  "AtomicMin",
  "Brcb",
  "Cast",
  "Compare",
  "Concat",
  "CrossCoreSetFlag",
  "CrossCoreWaitFlag",
  "DataCopy",
  "DataCopyPad",
  "DataSyncBarrier",
  "Div",
  "Duplicate",
  "Exp",
  "Gather",
  "GatherMask",
  "GetBlockIdx",
  "GetBlockNum",
  "GetLocalTaskId",
  "GetTPipePtr",
  "InitGlobalMemory",
  "LoadData",
  "LoadDataWithTranspose",
  "Ln",
  "Max",
  "Mins",
  "Mmad",
  "Mul",
  "Muls",
  "PipeBarrier",
  "ReduceMax",
  "ReduceMin",
  "ReduceSum",
  "Relu",
  "SetAtomicAdd",
  "SetAtomicMax",
  "SetAtomicMin",
  "SetFlag",
  "SetMaskCount",
  "SetMaskNorm",
  "SetVectorMask",
  "Sqrt",
  "Sub",
  "SyncAll",
  "Transpose",
  "WaitFlag",
  "WholeReduceMax",
  "WholeReduceMin",
  "WholeReduceSum",
]);

const COMPLETION_SNIPPETS = Object.freeze([
  {
    label: "ascend-kernel",
    kind: "snippet",
    detail: "Ascend C kernel entry",
    insertText: [
      "extern \"C\" __global__ __aicore__ void ${1:kernel_name}(__gm__ ${2:uint8_t} *${3:input}) {",
      "    ${0}",
      "}",
    ].join("\n"),
  },
  {
    label: "ascend-pipeline",
    kind: "snippet",
    detail: "Ascend C TPipe/TQue skeleton",
    insertText: [
      "AscendC::TPipe ${1:pipe};",
      "AscendC::TQue<AscendC::TPosition::${2:VECIN}, ${3:1}> ${4:queue};",
      "${1:pipe}.InitBuffer(${4:queue}, ${3:1}, ${5:bufferSize});",
    ].join("\n"),
  },
]);

const FUNCTION_SNIPPETS = Object.freeze({
  DataCopy: "DataCopy(${1:dst}, ${2:src}, ${3:count})",
  DataCopyPad: "DataCopyPad(${1:dst}, ${2:src}, ${3:params}, ${4:padParams})",
  PipeBarrier: "PipeBarrier<${1:PIPE_ALL}>()",
  SetFlag: "SetFlag<${1:HardEvent::MTE2_V}>(${2:eventId})",
  WaitFlag: "WaitFlag<${1:HardEvent::MTE2_V}>(${2:eventId})",
  SyncAll: "SyncAll()",
});

const keywordSet = new Set(ASCEND_C_KEYWORDS);
const typeSet = new Set(ASCEND_C_TYPES);
const functionSet = new Set(ASCEND_C_FUNCTIONS);

export function getEditorLanguageId(filePath) {
  const normalized = String(filePath || "").toLowerCase();
  return /\.(?:asc|cce|c|cc|cpp|cxx|h|hh|hpp|hxx)$/.test(normalized) ? "cpp" : "plaintext";
}

function maskCommentsAndStrings(source) {
  const chars = [...String(source || "")];
  const masked = chars.slice();
  let state = "code";

  for (let index = 0; index < chars.length; index += 1) {
    const char = chars[index];
    const next = chars[index + 1];

    if (state === "code") {
      if (char === "/" && next === "/") {
        masked[index] = " ";
        masked[index + 1] = " ";
        index += 1;
        state = "line-comment";
      } else if (char === "/" && next === "*") {
        masked[index] = " ";
        masked[index + 1] = " ";
        index += 1;
        state = "block-comment";
      } else if (char === '"') {
        masked[index] = " ";
        state = "string";
      } else if (char === "'") {
        masked[index] = " ";
        state = "character";
      }
      continue;
    }

    if (char !== "\n" && char !== "\r") masked[index] = " ";

    if (state === "line-comment" && (char === "\n" || char === "\r")) {
      state = "code";
    } else if (state === "block-comment" && char === "*" && next === "/") {
      masked[index + 1] = " ";
      index += 1;
      state = "code";
    } else if ((state === "string" || state === "character") && char === "\\") {
      if (index + 1 < chars.length) {
        if (chars[index + 1] !== "\n" && chars[index + 1] !== "\r") masked[index + 1] = " ";
        index += 1;
      }
    } else if (state === "string" && char === '"') {
      state = "code";
    } else if (state === "character" && char === "'") {
      state = "code";
    }
  }

  return masked.join("");
}

export function collectAscendSemanticTokens(source) {
  const text = String(source || "");
  const masked = maskCommentsAndStrings(text);
  const tokens = [];
  const wordPattern = /\b(?:__[A-Za-z0-9_]+__|[A-Za-z_][A-Za-z0-9_]*)\b/g;
  let currentLine = 0;
  let currentLineStart = 0;
  let scannedOffset = 0;
  let match;

  while ((match = wordPattern.exec(masked))) {
    for (let index = scannedOffset; index < match.index; index += 1) {
      if (text[index] === "\n") {
        currentLine += 1;
        currentLineStart = index + 1;
      }
    }
    scannedOffset = match.index + match[0].length;
    const word = match[0];
    let type = "";
    if (keywordSet.has(word)) type = "keyword";
    else if (typeSet.has(word)) type = "type";
    else if (functionSet.has(word)) type = "function";
    if (!type) continue;

    tokens.push({
      text: word,
      type,
      offset: match.index,
      line: currentLine,
      startCharacter: match.index - currentLineStart,
      length: word.length,
    });
  }

  return tokens;
}

export function buildAscendCompletionSpecs() {
  const specs = [
    ...ASCEND_C_KEYWORDS.map((label) => ({
      label,
      kind: "keyword",
      detail: "Ascend C compiler extension",
      insertText: label,
    })),
    ...ASCEND_C_TYPES.map((label) => ({
      label,
      kind: "type",
      detail: "AscendC public type",
      insertText: label,
    })),
    ...ASCEND_C_FUNCTIONS.map((label) => ({
      label,
      kind: "function",
      detail: "AscendC public API",
      insertText: FUNCTION_SNIPPETS[label] || `${label}(\${1})`,
    })),
    ...COMPLETION_SNIPPETS,
  ];

  const uniqueByLabel = new Map();
  specs.forEach((item) => {
    if (!uniqueByLabel.has(item.label)) uniqueByLabel.set(item.label, Object.freeze({ ...item }));
  });
  return [...uniqueByLabel.values()].sort((left, right) => left.label.localeCompare(right.label));
}
