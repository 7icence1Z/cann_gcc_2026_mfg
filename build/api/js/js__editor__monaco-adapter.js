import {
  buildAscendCompletionSpecs,
  collectAscendSemanticTokens,
  getEditorLanguageId,
} from "./ascend-c-language.js";

const ASCEND_URI_SCHEME = "cannjudge-ascendc";
const SEMANTIC_TYPES = Object.freeze(["keyword", "type", "function"]);
let providersRegistered = false;
let sessionSequence = 0;

function isAscendEditorModel(model) {
  return model?.uri?.scheme === ASCEND_URI_SCHEME;
}

export function buildAscendMonacoTheme() {
  return {
    base: "vs",
    inherit: true,
    semanticHighlighting: true,
    rules: [
      { token: "keyword", foreground: "7C3AED", fontStyle: "bold" },
      { token: "type", foreground: "0369A1" },
      { token: "function", foreground: "1D4ED8" },
    ],
    colors: {
      "editor.background": "#FFFFFF",
      "editor.foreground": "#2F3442",
      "editorLineNumber.foreground": "#B0B6C2",
      "editorLineNumber.activeForeground": "#5C6474",
      "editor.selectionBackground": "#DCE5FF",
      "editor.inactiveSelectionBackground": "#EEF2FF",
      "editorSuggestWidget.background": "#FFFFFF",
      "editorSuggestWidget.border": "#D9D9D9",
      "editorSuggestWidget.foreground": "#262626",
      "editorSuggestWidget.selectedBackground": "#00000025",
      "editorSuggestWidget.selectedForeground": "#1F1F1F",
      "editorSuggestWidget.highlightForeground": "#0066CC",
      "editorSuggestWidget.focusHighlightForeground": "#004A99",
      "editorSuggestWidget.selectedIconForeground": "#1F1F1F",
      "editorIndentGuide.background1": "#EEF1F6",
      "editorIndentGuide.activeBackground1": "#C7CEDA",
    },
  };
}

function registerAscendProviders(monaco) {
  if (providersRegistered) return;
  providersRegistered = true;

  const completionKind = {
    keyword: monaco.languages.CompletionItemKind.Keyword,
    type: monaco.languages.CompletionItemKind.Class,
    function: monaco.languages.CompletionItemKind.Function,
    snippet: monaco.languages.CompletionItemKind.Snippet,
  };
  const completionSpecs = buildAscendCompletionSpecs();

  monaco.languages.registerCompletionItemProvider("cpp", {
    triggerCharacters: ["_", ":"],
    provideCompletionItems(model, position) {
      if (!isAscendEditorModel(model)) return { suggestions: [] };
      const word = model.getWordUntilPosition(position);
      const range = {
        startLineNumber: position.lineNumber,
        endLineNumber: position.lineNumber,
        startColumn: word.startColumn,
        endColumn: word.endColumn,
      };
      return {
        suggestions: completionSpecs.map((item) => ({
          label: item.label,
          kind: completionKind[item.kind],
          detail: item.detail,
          documentation: item.detail,
          insertText: item.insertText,
          insertTextRules:
            item.kind === "function" || item.kind === "snippet"
              ? monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet
              : undefined,
          range,
          sortText: `${item.kind === "snippet" ? "0" : "1"}-${item.label}`,
        })),
      };
    },
  });

  const legend = { tokenTypes: [...SEMANTIC_TYPES], tokenModifiers: [] };
  monaco.languages.registerDocumentSemanticTokensProvider("cpp", {
    getLegend() {
      return legend;
    },
    provideDocumentSemanticTokens(model) {
      if (!isAscendEditorModel(model)) return { data: new Uint32Array() };
      const data = [];
      let previousLine = 0;
      let previousStart = 0;
      collectAscendSemanticTokens(model.getValue()).forEach((token) => {
        const deltaLine = token.line - previousLine;
        const deltaStart = deltaLine === 0 ? token.startCharacter - previousStart : token.startCharacter;
        data.push(deltaLine, deltaStart, token.length, SEMANTIC_TYPES.indexOf(token.type), 0);
        previousLine = token.line;
        previousStart = token.startCharacter;
      });
      return { data: new Uint32Array(data) };
    },
    releaseDocumentSemanticTokens() {},
  });

  monaco.editor.defineTheme("cannjudge-ascend-light", buildAscendMonacoTheme());
}

export function mountMonacoEditor(monaco, container, options) {
  container.replaceChildren();
  return monaco.editor.create(container, options);
}

export function buildMonacoEditorOptions({ model, readOnly }) {
  return {
    model,
    theme: "cannjudge-ascend-light",
    automaticLayout: true,
    readOnly,
    ariaLabel: "Ascend C 代码编辑器",
    fontFamily: "'JetBrains Mono', Consolas, 'SFMono-Regular', monospace",
    fontSize: 14,
    lineHeight: 22,
    lineNumbers: "on",
    lineNumbersMinChars: 3,
    glyphMargin: false,
    folding: true,
    foldingHighlight: true,
    showFoldingControls: "mouseover",
    renderLineHighlight: "line",
    scrollBeyondLastLine: false,
    smoothScrolling: true,
    cursorSmoothCaretAnimation: "on",
    cursorBlinking: "smooth",
    wordWrap: "off",
    tabSize: 4,
    insertSpaces: true,
    detectIndentation: true,
    bracketPairColorization: { enabled: true },
    guides: { bracketPairs: true, indentation: true },
    autoClosingBrackets: "always",
    autoClosingQuotes: "always",
    autoIndent: "advanced",
    formatOnPaste: false,
    quickSuggestions: { other: true, comments: false, strings: false },
    suggestOnTriggerCharacters: true,
    acceptSuggestionOnEnter: "on",
    snippetSuggestions: "top",
    parameterHints: { enabled: true },
    "semanticHighlighting.enabled": true,
    minimap: { enabled: false },
    overviewRulerLanes: 0,
    hideCursorInOverviewRuler: true,
    padding: { top: 10, bottom: 10 },
    fixedOverflowWidgets: true,
    contextmenu: true,
    autoDetectHighContrast: false,

    // Monaco 0.56 enables these experimental browser paths by default. The
    // stable DOM input/whitespace paths avoid EditContext focus loss and SVG
    // whitespace artifacts in embedded Chromium/Edge environments.
    editContext: false,
    experimentalGpuAcceleration: "off",
    experimentalWhitespaceRendering: "off",
    renderWhitespace: "none",
  };
}

export async function createAscendMonacoSession({
  container,
  files,
  activeFile,
  onDidChange,
  onSaveDraft,
}) {
  if (!container) throw new Error("Monaco editor container is missing");

  const monacoModuleUrl = new URL("../../vendor/monaco/monaco-entry.js", import.meta.url);
  globalThis.MonacoEnvironment = {
    getWorkerUrl() {
      return new URL("./monaco-editor.worker.js", monacoModuleUrl).href;
    },
  };
  const { monaco, ensureMonacoStylesheet } = await import(monacoModuleUrl.href);
  await ensureMonacoStylesheet();
  registerAscendProviders(monaco);

  const sessionId = ++sessionSequence;
  const models = new Map();
  const modelDisposables = new Map();
  const viewStates = new Map();
  const fileMeta = new Map();
  let currentFile = "";

  const createModel = (file) => {
    const fileKey = String(file.key || file.path || "");
    if (!fileKey || models.has(fileKey)) return models.get(fileKey) || null;
    const uri = monaco.Uri.from({
      scheme: ASCEND_URI_SCHEME,
      path: `/${sessionId}/${fileKey.replace(/\\/g, "/")}`,
    });
    const model = monaco.editor.createModel(
      String(file.content || ""),
      getEditorLanguageId(fileKey),
      uri
    );
    models.set(fileKey, model);
    fileMeta.set(fileKey, { ...file, key: fileKey });
    modelDisposables.set(
      fileKey,
      model.onDidChangeContent(() => {
        onDidChange?.(fileKey, model.getValue());
      })
    );
    return model;
  };

  files.forEach(createModel);
  const initialModel = models.get(activeFile) || models.values().next().value || null;
  currentFile = models.has(activeFile) ? activeFile : fileMeta.keys().next().value || "";

  const editor = mountMonacoEditor(
    monaco,
    container,
    buildMonacoEditorOptions({
      model: initialModel,
      readOnly: fileMeta.get(currentFile)?.editable === false,
    })
  );

  editor.addAction({
    id: "cannjudge-save-draft",
    label: "保存草稿",
    keybindings: [monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS],
    run: () => onSaveDraft?.(),
  });

  const setActiveFile = (fileKey) => {
    if (!models.has(fileKey)) return false;
    if (currentFile) viewStates.set(currentFile, editor.saveViewState());
    currentFile = fileKey;
    editor.setModel(models.get(fileKey));
    editor.updateOptions({ readOnly: fileMeta.get(fileKey)?.editable === false });
    const viewState = viewStates.get(fileKey);
    if (viewState) editor.restoreViewState(viewState);
    editor.focus();
    return true;
  };

  return {
    addFile(file) {
      return createModel(file);
    },
    removeFile(fileKey) {
      if (!models.has(fileKey)) return;
      if (currentFile === fileKey) editor.setModel(null);
      modelDisposables.get(fileKey)?.dispose();
      modelDisposables.delete(fileKey);
      models.get(fileKey)?.dispose();
      models.delete(fileKey);
      fileMeta.delete(fileKey);
      viewStates.delete(fileKey);
      if (currentFile === fileKey) currentFile = "";
    },
    setActiveFile,
    getValue(fileKey = currentFile) {
      return models.get(fileKey)?.getValue() || "";
    },
    getCurrentFile() {
      return currentFile;
    },
    focus() {
      editor.focus();
    },
    scrollToTop() {
      editor.setScrollTop(0);
      editor.focus();
    },
    layout() {
      editor.layout();
    },
    dispose() {
      editor.dispose();
      modelDisposables.forEach((disposable) => disposable.dispose());
      models.forEach((model) => model.dispose());
      modelDisposables.clear();
      models.clear();
      viewStates.clear();
      fileMeta.clear();
    },
  };
}
