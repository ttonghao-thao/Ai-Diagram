import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, ApiError, type Health, type NativeFormat, type PatchIntent, type Quality, type Theme } from './api';
import { DraftIcons, editableIconGraph } from './components/DraftIcons';
import { Materials, Themes } from './components/Materials';
import { QualityPanel } from './components/QualityPanel';
import { SAMPLE_ENTERPRISE_NETWORK } from './samples/enterpriseNetwork';
import MULTI_SITE_NETWORK from '../../fixtures/templates/multi_site_network.graph.json';

const SAMPLE_NETWORK = {
  schemaVersion: '1.0',
  diagramId: 'demo_network',
  name: '示例拓扑（演示）',
  diagramType: 'network_topology',
  nodes: [
    { id: 'sw1', label: '核心交换机', kind: 'switch' },
    { id: 'srv1', label: '业务服务器', kind: 'server' },
  ],
  groups: [],
  edges: [
    { id: 'l1', source: 'sw1', target: 'srv1', kind: 'physical', direction: 'undirected' },
  ],
  layout: { algorithm: 'layered', direction: 'DOWN', preserveManualPositions: true },
};

const SAMPLE_BUSINESS = {
  schemaVersion: '1.0',
  diagramId: 'demo_business',
  name: '示例业务架构（演示）',
  diagramType: 'business_architecture',
  nodes: [
    { id: 'gateway', label: '接口网关', kind: 'service' },
    { id: 'content', label: '内容服务', kind: 'service' },
    { id: 'database', label: '中心内容库', kind: 'database' },
  ],
  groups: [],
  edges: [
    { id: 'e1', source: 'gateway', target: 'content', kind: 'dataflow', direction: 'forward', label: '内容请求' },
    { id: 'e2', source: 'content', target: 'database', kind: 'dataflow', direction: 'bidirectional', label: '内容读写' },
  ],
  layout: { algorithm: 'layered', direction: 'DOWN', preserveManualPositions: true },
};

type Issue = { code: string; message: string; relatedIds?: string[]; severity?: string; requiresConfirmation?: boolean };

function IssueList({ issues }: { issues: Issue[] }) {
  if (!issues.length) return null;
  return (
    <ul className="issues">
      {issues.map((it, i) => (
        <li key={i} className={it.requiresConfirmation ? 'warn-confirm' : 'warn'}>
          <b>{it.code}</b>：{it.message}
          {it.requiresConfirmation ? '（需人工确认）' : ''}
        </li>
      ))}
    </ul>
  );
}

function ErrorBox({ err }: { err: ApiError | null }) {
  if (!err) return null;
  return (
    <div className="error">
      <b>错误 {err.code}</b>：{err.message}
      {err.details ? <pre>{JSON.stringify(err.details, null, 2)}</pre> : null}
    </div>
  );
}

interface DiagramInfo { id: string; name: string; diagramType: string; currentVersion: number; updatedAt: string }

export default function App() {
  const [tab, setTab] = useState<'generate' | 'native' | 'parse' | 'validate' | 'versions' | 'import' | 'patch' | 'materials' | 'themes'>('generate');
  const [health, setHealth] = useState<Health | null>(null);

  const [themes, setThemes] = useState<Theme[]>([]);
  useEffect(() => { api.themes().then(({ data }) => setThemes(data.themes)).catch(() => setThemes([])); }, []);
  const refreshHealth = useCallback(() => {
    api.health().then(({ data }) => setHealth(data)).catch(() => setHealth(null));
  }, []);
  useEffect(refreshHealth, [refreshHealth]);

  return (
    <div className="layout">
      <header>
        <h1>AI 图纸工作台</h1>
        <span className="health">
          {health
            ? `drawio-mcp ${health.rendererAvailable ? '可用' : '不可用'} · LLM ${health.llm.enabled ? `启用（${health.llm.provider}）` : '关闭'}`
            : '服务端未连接'}
          <button className="ghost" onClick={refreshHealth}>刷新</button>
        </span>
      </header>
      <nav>
        {([['generate', '生成图纸'], ['native', '源格式转换'], ['parse', '文本解析'], ['validate', '校验 Graph'], ['versions', '图纸与版本'],
          ['import', '导入回导'], ['patch', 'AI 修改'], ['themes', '主题'], ['materials', '素材']] as const).map(
          ([key, label]) => (
            <button key={key} aria-current={tab === key ? "page" : undefined} className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>
              {label}
            </button>
          ),
        )}
      </nav>
      <main>
        {tab === 'generate' && <GenerateTab themes={themes} llmEnabled={!!health?.llm.enabled} />}
        {tab === 'native' && <NativeTab />}
        {tab === 'parse' && <ParseTab />}
        {tab === 'validate' && <ValidateTab />}
        {tab === 'versions' && <VersionsTab />}
        {tab === 'import' && <ImportTab />}
        {tab === 'patch' && <PatchTab themes={themes} />}
        {tab === 'themes' && <Themes themes={themes} />}
        {tab === 'materials' && <Materials />}
      </main>
      <footer>使用 Windows draw.io Desktop 编辑下载的图纸，再上传新版本。</footer>
    </div>
  );
}

const DRAWING_OPTIONS = [
  ['algorithm', '布局方式', [['layered', '层级布局'], ['grouped', '分区布局'], ['star', '中心放射']]],
  ['direction', '布局方向', [['DOWN', '从上到下'], ['RIGHT', '从左到右'], ['UP', '从下到上'], ['LEFT', '从右到左']]],
  ['edgeRouting', '连线方式', [['auto', '自动避障'], ['straight', '直线'], ['orthogonal', '正交线']]],
  ['edgeLabelPolicy', '连线标签', [['hidden', '隐藏'], ['explicit_only', '仅显式标签'], ['all', '显示全部']]],
  ['edgeArrowPolicy', '箭头', [['semantic', '按关系类型'], ['hidden', '全部隐藏']]],
] as const;

function newDraftGraph<T extends { diagramId: string }>(graph: T): T {
  const suffix = crypto.getRandomValues(new Uint32Array(2)).join('_');
  const prefix = graph.diagramId.slice(0, 63 - suffix.length);
  return { ...graph, diagramId: `${prefix}_${suffix}` };
}

function GenerateTab({ themes, llmEnabled }: { themes: Theme[]; llmEnabled: boolean }) {
  const [mode, setMode] = useState<'text' | 'json'>('text');
  const [text, setText] = useState(() => JSON.stringify(newDraftGraph(SAMPLE_NETWORK), null, 2));
  const [description, setDescription] = useState('');
  const [diagramType, setDiagramType] = useState('auto');
  const [options, setOptions] = useState<Record<string, string>>({});
  const [showGroups, setShowGroups] = useState(true);
  const [draft, setDraft] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [result, setResult] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);
  const candidate = err?.code === 'VISUAL_CONFIRMATION_REQUIRED'
    ? err.details as { diagramId: string; confirmationToken: string; quality: Quality } | undefined
    : undefined;
  const usingText = mode === 'text' && llmEnabled;
  const iconGraph = useMemo(() => editableIconGraph(usingText ? (draft?.schemaValid ? draft.graph : null) : text),
    [draft, text, usingText]);

  const chooseSample = (sample: unknown) => {
    setMode('json'); setText(JSON.stringify(sample, null, 2)); setDraft(null); setErr(null); setResult(null);
  };
  const changeOption = (key: string, value: string) => {
    setOptions((current) => ({ ...current, [key]: value })); setDraft(null);
  };

  const submit = async (previewOnly: boolean, confirmDraft = false) => {
    setErr(null); setResult(null); setBusy(true);
    try {
      let graph;
      if (usingText) {
        let parsed = draft;
        if (!parsed) {
          const { algorithm, direction, ...style } = options;
          const appearance = Object.fromEntries(Object.entries(style).filter(([, value]) => value));
          const { data } = await api.parseText(description, diagramType, {
            ...(algorithm ? { algorithm } : {}), ...(direction ? { direction } : {}),
            appearance: { ...appearance, ...(!showGroups ? { showGroups: false } : {}) },
          });
          parsed = { ...data, graph: newDraftGraph(data.graph) };
          setDraft(parsed);
        }
        if (!parsed || previewOnly || !parsed.schemaValid || (!confirmDraft &&
          (parsed.documentWarnings ?? parsed.graph.warnings ?? []).some((warning: Issue) => warning.requiresConfirmation))) return;
        graph = parsed.graph;
      } else {
        try { graph = JSON.parse(text); } catch (error) {
          throw new ApiError('LOCAL_JSON', `JSON 解析失败：${String(error)}`);
        }
      }
      const { data } = await api.createDiagram(graph, confirmDraft);
      setResult(data);
    } catch (error) {
      setErr(error as ApiError);
    } finally {
      setBusy(false);
    }
  };

  const acceptDrawing = async (save: boolean) => {
    if (!candidate?.confirmationToken) return;
    setBusy(true);
    try {
      if (save) {
        const { data } = await api.confirmDrawing(candidate.diagramId, candidate.confirmationToken);
        setResult(data); setErr(null);
      } else {
        const preview = await api.previewDrawing(candidate.diagramId, candidate.confirmationToken);
        const url = URL.createObjectURL(preview);
        const link = document.createElement('a');
        link.href = url;
        link.download = 'drawing-preview.drawio';
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 60_000);
      }
    } catch (error) {
      setErr(error as ApiError);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <h2>生成图纸</h2>
      <div className="toolbar">
        <button disabled={!llmEnabled} aria-pressed={usingText} onClick={() => setMode('text')}>自然语言</button>
        <button aria-pressed={!usingText} onClick={() => setMode('json')}>Graph JSON</button>
        <button onClick={() => chooseSample(SAMPLE_NETWORK)}>网络示例</button>
        <button onClick={() => chooseSample(SAMPLE_BUSINESS)}>业务示例</button>
        <button onClick={() => chooseSample(SAMPLE_ENTERPRISE_NETWORK)}>组网图模板</button>
        <button disabled={busy} onClick={() => chooseSample(newDraftGraph(MULTI_SITE_NETWORK))}>三机房精确布局模板</button>
        <button disabled={busy} onClick={() => chooseSample(newDraftGraph({
          ...MULTI_SITE_NETWORK, layout: { ...MULTI_SITE_NETWORK.layout, constraints: [] },
        }))}>三机房自动布局模板</button>
      </div>
      {usingText ? (
        <>
          <label htmlFor="diagram-description">绘图需求</label>
          <textarea id="diagram-description" rows={7} value={description} maxLength={10000}
            placeholder="例如，公网连接防火墙，防火墙连接核心交换机。"
            onChange={(e) => { setDescription(e.target.value); setDraft(null); }} />
          <div className="option-grid">
            <label>图纸类型 <select value={diagramType} onChange={(e) => { setDiagramType(e.target.value); setDraft(null); }}>
              <option value="auto">自动识别</option><option value="network_topology">网络拓扑</option>
              <option value="business_architecture">业务架构</option>
            </select></label>
            <label>绘图主题 <select value={options.themeId ?? ''} onChange={(e) => changeOption('themeId', e.target.value)}>
              <option value="">按需求选择</option>{themes.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
            </select></label>
            {DRAWING_OPTIONS.map(([key, label, values]) => (
              <label key={key}>{label} <select value={options[key] ?? ''} onChange={(e) => changeOption(key, e.target.value)}>
                <option value="">按需求选择</option>{values.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
              </select></label>
            ))}
            <label className="check"><input type="checkbox" checked={showGroups}
              onChange={(e) => { setShowGroups(e.target.checked); setDraft(null); }} /> 显示分组</label>
          </div>
        </>
      ) : (
        <textarea aria-label="Graph JSON" rows={14} value={text}
          onChange={(e) => { setText(e.target.value); setErr(null); }} spellCheck={false} />
      )}
      {iconGraph && <DraftIcons key={iconGraph.diagramId} graph={iconGraph} disabled={busy} onChange={(graph) => {
        if (usingText) setDraft((current) => current && { ...current, graph });
        else setText(JSON.stringify(graph, null, 2));
        setResult(null);
      }} />}
      <div className="toolbar">
        {usingText && <button disabled={busy || !description.trim()} onClick={() => submit(true)}>解析草稿</button>}
        <button className="primary" disabled={busy || usingText && !description.trim()} onClick={() => submit(false)}>
          {busy ? '处理中…' : '生成 .drawio'}
        </button>
      </div>
      <ErrorBox err={err} />
      {draft && usingText && (
        <details open={!draft.schemaValid || !result}>
          <summary>解析结果</summary>
          {draft.layoutPlan && <p>布局模式 {draft.layoutPlan.layoutMode}{draft.layoutPlan.templateId && ` · ${draft.layoutPlan.templateId}`}</p>}
          <IssueList issues={[...(draft.semanticErrors ?? []), ...(draft.semanticWarnings ?? []),
            ...(draft.documentWarnings ?? draft.graph.warnings ?? [])]} />
          <button onClick={() => chooseSample(draft.graph)}>编辑 Graph JSON</button>
          {draft.schemaValid && draft.status === 'NEEDS_CONFIRMATION' && (
            <button disabled={busy} onClick={() => submit(false, true)}>确认所列关系并生成</button>
          )}
          <pre>{JSON.stringify(draft.graph, null, 2)}</pre>
        </details>
      )}
      {candidate?.confirmationToken && (
        <div className="toolbar">
          <button disabled={busy} onClick={() => acceptDrawing(false)}>下载候选图</button>
          <button disabled={busy} onClick={() => acceptDrawing(true)}>接受视觉提示并保存</button>
        </div>
      )}
      {result && (
        <div className="ok" role="status">
          已生成 <b>{result.diagram.name}</b> v{result.diagram.currentVersion}
          {'　'}<a href={api.exportUrl(result.diagram.id, result.diagram.currentVersion)} download>下载 .drawio</a>
          <IssueList issues={result.warnings ?? []} />
        </div>
      )}
      <QualityPanel quality={result?.quality ?? candidate?.quality} />
    </section>
  );
}

function NativeTab() {
  const [format, setFormat] = useState<NativeFormat>('mermaid');
  const [source, setSource] = useState('');
  const [layout, setLayout] = useState(false);
  const [reference, setReference] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [err, setErr] = useState<ApiError | null>(null);
  const canLayout = format === 'xml' || format === 'mermaid';

  async function convert() {
    setBusy(true); setErr(null); setMessage('');
    try {
      let input: string | object = source;
      if (format === 'semantic') {
        try { input = JSON.parse(source); }
        catch { throw new ApiError('LOCAL_JSON', '语义描述需要有效的 JSON'); }
      }
      const { file, warnings } = await api.convertDrawio(format, input, canLayout && layout);
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'diagram.drawio';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setMessage(warnings ? '已下载 .drawio。官方转换返回了内容提示，请核对图纸。' : '已下载 .drawio');
    } catch (error) {
      setErr(error as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>源格式转换</h2>
      <p className="hint">转换为可在 draw.io Desktop 编辑的文件。使用 Graph JSON 创建可管理版本的图纸。</p>
      <div className="toolbar">
        <label>源格式 <select value={format} onChange={(event) => {
          setFormat(event.target.value as NativeFormat); setReference(''); setMessage(''); setErr(null);
        }}>
          <option value="mermaid">Mermaid</option><option value="semantic">流程图 / 泳道语义 JSON</option>
          <option value="plantuml">PlantUML</option><option value="csv">draw.io CSV</option><option value="xml">draw.io XML</option>
        </select></label>
        {canLayout && <label className="check"><input type="checkbox" checked={layout}
          onChange={(event) => setLayout(event.target.checked)} /> ELK 布局</label>}
        {canLayout && <button onClick={() => {
          void api.reference(format as 'xml' | 'mermaid').then(({ data }) => setReference(data.reference))
            .catch((error) => setErr(error));
        }}>官方格式说明</button>}
      </div>
      <textarea aria-label="绘图源内容" rows={12} spellCheck={false} value={source}
        onChange={(event) => setSource(event.target.value)} />
      <button className="primary" disabled={busy || !source.trim()} onClick={convert}>
        {busy ? '转换中…' : '转换并下载 .drawio'}
      </button>
      <ErrorBox err={err} />
      {message && <p className="ok" role="status">{message}</p>}
      {reference && <details open><summary>官方格式说明</summary><pre>{reference}</pre></details>}
    </section>
  );
}

function ParseTab() {
  const [text, setText] = useState('一台核心交换机连接三台服务器');
  const [diagramType, setDiagramType] = useState('network_topology');
  const [err, setErr] = useState<ApiError | null>(null);
  const [result, setResult] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setErr(null);
    setResult(null);
    setBusy(true);
    try {
      const { data } = await api.parseText(text, diagramType);
      setResult(data);
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <h2>文本 → Graph 草稿（不写入版本）</h2>
      <p className="hint">需启用 LLM（LLM_ENABLED=true，provider=mock 或 OpenAI-compatible）。</p>
      <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} />
      <p>
        <select value={diagramType} onChange={(e) => setDiagramType(e.target.value)}>
          <option value="network_topology">network_topology（网络拓扑）</option>
          <option value="business_architecture">business_architecture（业务架构）</option>
        </select>
        <button className="primary" disabled={busy} onClick={submit}>
          {busy ? '解析中…' : '解析草稿'}
        </button>
      </p>
      <ErrorBox err={err} />
      {result && (
        <div className="ok">
          <div>
            草稿包含 {result.graph.nodes.length} 个节点、{result.graph.edges.length} 条边；Schema 合法：
            {String(result.schemaValid)}
          </div>
          <IssueList issues={result.documentWarnings ?? []} />
          <details>
            <summary>查看 Graph JSON</summary>
            <pre>{JSON.stringify(result.graph, null, 2)}</pre>
          </details>
        </div>
      )}
    </section>
  );
}

function ValidateTab() {
  const [text, setText] = useState('');
  const [err, setErr] = useState<ApiError | null>(null);
  const [result, setResult] = useState<Record<string, any> | null>(null);

  const submit = async () => {
    setErr(null);
    setResult(null);
    let graph: unknown;
    try {
      graph = JSON.parse(text);
    } catch (e) {
      setErr(new ApiError('LOCAL_JSON', `JSON 解析失败：${String(e)}`));
      return;
    }
    try {
      const { data } = await api.validateGraph(graph);
      setResult(data);
    } catch (e) {
      setErr(e as ApiError);
    }
  };

  return (
    <section>
      <h2>校验 GraphDocument（不创建版本）</h2>
      <textarea rows={12} value={text} onChange={(e) => setText(e.target.value)} placeholder="粘贴 Graph JSON…" spellCheck={false} />
      <button className="primary" onClick={submit}>校验</button>
      <ErrorBox err={err} />
      {result && (
        <div className={result.ok ? 'ok' : 'error'}>
          {result.ok ? '✓ 结构与语义校验通过' : '✗ 校验未通过'}
          <IssueList issues={result.errors ?? []} />
          <IssueList issues={[...(result.warnings ?? []), ...(result.documentWarnings ?? [])]} />
        </div>
      )}
    </section>
  );
}

interface VersionInfo { version: number; parentVersion: number | null; origin: string; sha256: string; createdAt: string }

function useDiagrams(errFn: (e: ApiError) => void) {
  const [diagrams, setDiagrams] = useState<DiagramInfo[]>([]);
  const refresh = useCallback(() => {
    api.listDiagrams().then(({ data }) => setDiagrams((data as any).diagrams)).catch(errFn);
  }, [errFn]);
  useEffect(refresh, [refresh]);
  return { diagrams, refresh };
}

function DiagramPicker({ diagrams, value, onChange }: { diagrams: DiagramInfo[]; value: string | null; onChange: (id: string) => void }) {
  return (
    <select value={value ?? ''} onChange={(e) => onChange(e.target.value)}>
      <option value="" disabled>选择图纸…</option>
      {diagrams.map((d) => (
        <option key={d.id} value={d.id}>{d.id}（v{d.currentVersion}）</option>
      ))}
    </select>
  );
}

function DiffSummary({ diff }: { diff: any }) {
  const s = diff?.summary ?? {};
  const entries = Object.entries(s).filter(([k]) => k !== 'total');
  return (
    <table>
      <tbody>
        <tr><th colSpan={2}>差异摘要（共 {s.total ?? 0} 项）</th></tr>
        {entries.map(([k, v]) => (
          <tr key={k}><td>{k}</td><td>{String(v)}</td></tr>
        ))}
      </tbody>
    </table>
  );
}

function ImportTab() {
  const setErrSafe = useCallback((e: ApiError) => setErr(e), []);
  const { diagrams, refresh } = useDiagrams(setErrSafe);
  const [selected, setSelected] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [pages, setPages] = useState<Array<{ id: string; name: string }>>([]);
  const [pageId, setPageId] = useState('');
  const [preview, setPreview] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const current = diagrams.find((d) => d.id === selected);

  useEffect(() => {
    if (!file || file.size > 10 * 1024 * 1024) return;
    let active = true;
    void file.text().then(text => {
      if (!active) return;
      const root = new DOMParser().parseFromString(text, 'application/xml').documentElement;
      if (root.tagName !== 'mxfile') return;
      const choices = [...root.children].filter(page => page.tagName === 'diagram');
      if (choices.length > 1 && choices.length <= 32) {
        setPages(choices.flatMap(page => page.id ? [{ id: page.id, name: page.getAttribute('name') || page.id }] : []));
      }
    }).catch(() => { /* The upload endpoint handles unreadable files. */ });
    return () => { active = false; };
  }, [file]);

  const upload = async () => {
    setErr(null); setMsg(null); setPreview(null);
    if (!selected || !file || !current) {
      setErr(new ApiError('LOCAL_INPUT', '请选择图纸和 .drawio 文件'));
      return;
    }
    setBusy(true);
    try {
      const { data } = await api.importPreview(selected, file, current.currentVersion, pageId || undefined);
      setPreview(data);
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  };

  const commit = async () => {
    if (!selected || !preview) return;
    setBusy(true);
    try {
      const { data } = await api.importCommit(selected, preview.confirmationToken, current!.currentVersion);
      setMsg(`已提交为 v${(data as any).version.version}（保留未知对象 ${data.preservedUnknownCells} 个）`);
      setPreview(null);
      refresh();
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <h2>导入 Desktop 修改后的 .drawio（先预览差异，再确认提交）</h2>
      <p className="hint">
        上传 Windows draw.io Desktop 保存的文件。多页文件需选择本次导入和续编的页面。
      </p>
      <p>
        <DiagramPicker diagrams={diagrams} value={selected} onChange={(id) => { setSelected(id); setPreview(null); setMsg(null); }} />
        <input type="file" accept=".drawio,application/xml,text/xml" onChange={(e) => {
          setFile(e.target.files?.[0] ?? null); setPages([]); setPageId(''); setPreview(null);
        }} />
        {pages.length > 0 && <label>编辑页面 <select value={pageId} onChange={e => {
          setPageId(e.target.value); setPreview(null);
        }}>
          <option value="">选择页面</option>
          {pages.map(page => <option key={page.id} value={page.id}>{page.name}</option>)}
        </select></label>}
        <button className="primary" disabled={busy || !selected || !file || (pages.length > 0 && !pageId)} onClick={upload}>
          {busy ? '解析中…' : '上传并预览差异'}
        </button>
      </p>
      <ErrorBox err={err} />
      {msg && <div className="ok">{msg}</div>}
      {preview && (
        <div>
          <DiffSummary diff={preview.diff} />
          <IssueList issues={preview.warnings ?? []} />
          <QualityPanel quality={preview.quality} />
          {preview.requiresConfirmation ? (
            <p className="hint">包含删除/重接线等高风险变更，请核对差异后再提交。</p>
          ) : null}
          <button className="primary" disabled={busy} onClick={commit}>
            确认导入为新版本 v{preview.candidateVersion}
          </button>
        </div>
      )}
    </section>
  );
}

function PatchTab({ themes }: { themes: Theme[] }) {
  const setErrSafe = useCallback((e: ApiError) => setErr(e), []);
  const { diagrams, refresh } = useDiagrams(setErrSafe);
  const [selected, setSelected] = useState<string | null>(null);
  const [instruction, setInstruction] = useState('新增两台服务器并连接核心交换机');
  const [themeId, setThemeId] = useState('');
  const [patchMode, setPatchMode] = useState<'instruction' | 'theme'>('instruction');
  const [intent, setIntent] = useState<PatchIntent>('patch');
  const [preview, setPreview] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const current = diagrams.find((d) => d.id === selected);

  const runPreview = async () => {
    setErr(null); setMsg(null); setPreview(null);
    if (!selected || !current) return;
    setBusy(true);
    try {
      const body = patchMode === 'theme' ? {
        intent: 'restyle' as const,
        patch: { baseVersion: current.currentVersion, operations: [
          { op: 'update_theme', id: selected, changes: { themeId } },
        ] },
      } : { instruction, intent };
      const { data } = await api.patchPreview(selected, body);
      setPreview(data);
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  };

  const apply = async () => {
    if (!selected || !preview || !current) return;
    setBusy(true);
    try {
      const { data } = await api.patchApply(selected, preview.confirmationToken, current.currentVersion);
      setMsg(`已应用并生成 v${(data as any).version.version}；受影响对象：${(data as any).impactedIds.join(', ')}`);
      setPreview(null);
      refresh();
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <h2>AI 增量修改（指令 → Patch 预览 → 确认应用）</h2>
      <p className="hint">
        示例指令：新增两台服务器并连接核心交换机 / 删除服务器 02 / 重命名外部网络为互联网出口。手工移动过的对象不会被自动挪动。
      </p>
      <p>
        <DiagramPicker diagrams={diagrams} value={selected} onChange={(id) => { setSelected(id); setPreview(null); setMsg(null); }} />
      </p>
      <div className="toolbar">
        <button aria-pressed={patchMode === 'instruction'} onClick={() => { setPatchMode('instruction'); setPreview(null); }}>自然语言指令</button>
        <button aria-pressed={patchMode === 'theme'} onClick={() => { setPatchMode('theme'); setPreview(null); }}>切换整图主题</button>
      </div>
      {patchMode === 'theme' ? (
        <label>新主题 <select value={themeId} onChange={(e) => { setThemeId(e.target.value); setPreview(null); }}>
          <option value="">选择主题</option>{themes.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
        </select></label>
      ) : (
        <>
          <label>修改范围 <select value={intent} onChange={e => { setIntent(e.target.value as PatchIntent); setPreview(null); }}>
            <option value="patch">内容修改</option>
            <option value="restyle">仅修改样式</option>
            <option value="relayout">仅调整布局</option>
          </select></label>
          <textarea aria-label="图纸修改指令" rows={2} value={instruction}
            onChange={(e) => { setInstruction(e.target.value); setPreview(null); }} />
        </>
      )}
      <button className="primary" disabled={busy || !selected || (patchMode === 'theme' ? !themeId : !instruction.trim())} onClick={runPreview}>
        {busy ? '分析中…' : '预览 Patch'}
      </button>
      <ErrorBox err={err} />
      {msg && <div className="ok">{msg}{'　'}<a href={api.exportUrl(selected!)} download>下载新版本</a></div>}
      {preview && (
        <div className={preview.requiresConfirmation ? 'error' : 'ok'}>
          <div>
            需要确认：<b>{String(preview.requiresConfirmation)}</b>
            {preview.confirmationReasons?.length ? `（${preview.confirmationReasons.join('；')}）` : ''}
          </div>
          <div>受影响对象：{preview.impactedIds?.join(', ')}</div>
          <IssueList issues={preview.warnings ?? []} />
          <QualityPanel quality={preview.quality} />
          <details>
            <summary>布局计划与差异</summary>
            <pre>{JSON.stringify({ patch: preview.patch, layoutPlan: preview.layoutPlan, diff: preview.diff }, null, 2)}</pre>
          </details>
          <button className="primary" disabled={busy} onClick={apply}>确认应用</button>
        </div>
      )}
    </section>
  );
}

function VersionsTab() {
  const [diagrams, setDiagrams] = useState<DiagramInfo[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [versions, setVersions] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busyVersion, setBusyVersion] = useState(false);
  const [layoutMsg, setLayoutMsg] = useState<string | null>(null);
  const [quality, setQuality] = useState<Quality | null>(null);
  const [strategy, setStrategy] = useState('layered');
  const [direction, setDirection] = useState('');
  const [nodeIds, setNodeIds] = useState('');

  const refresh = useCallback(() => {
    api.listDiagrams().then(({ data }) => {
      setDiagrams((data as any).diagrams);
    }).catch((e) => setErr(e as ApiError));
  }, []);
  useEffect(refresh, [refresh]);

  const openVersions = useCallback(async (id: string) => {
    setSelected(id);
    try { const { data } = await api.listVersions(id); setVersions(data); }
    catch (error) { setErr(error as ApiError); }
  }, []);

  const relayout = async () => {
    if (!selected || !versions) return;
    setBusyVersion(true);
    setLayoutMsg(null);
    try {
      const nodes = nodeIds.trim().split(/[ ,，]+/).filter(Boolean);
      const { data } = await api.layoutDiagram(selected, versions.currentVersion, {
        algorithm: strategy, ...(direction ? { direction } : {}), scope: nodes.length ? 'local' : 'global',
        nodeIds: nodes, preserveStyles: true, preserveLockedPositions: true,
      });
      setLayoutMsg(`已生成新版本 v${data.version.version}`);
      setQuality(data.quality);
      await openVersions(selected);
    } catch (e) {
      setLayoutMsg(`重排失败：${(e as ApiError).code} ${(e as ApiError).message}`);
    } finally {
      setBusyVersion(false);
    }
  };

  const rollback = async (targetVersion: number) => {
    if (!selected) return;
    if (!window.confirm(`回滚到 v${targetVersion}？将以该版本内容创建新版本（不删除历史）。`)) return;
    setBusyVersion(true);
    setLayoutMsg(null);
    try {
      const { data } = await api.rollback(selected, targetVersion, versions!.currentVersion);
      setLayoutMsg(`已回滚：新版本 v${(data as any).version.version}（内容取自 v${(data as any).rolledBackTo}）`);
      await openVersions(selected);
    } catch (e) {
      setLayoutMsg(`回滚失败：${(e as ApiError).code} ${(e as ApiError).message}`);
    } finally {
      setBusyVersion(false);
    }
  };

  return (
    <section>
      <h2>图纸与版本</h2>
      <button className="ghost" onClick={refresh}>刷新列表</button>
      <ErrorBox err={err} />
      <table>
        <thead>
          <tr><th>ID</th><th>名称</th><th>类型</th><th>当前版本</th><th></th></tr>
        </thead>
        <tbody>
          {diagrams.map((d) => (
            <tr key={d.id} className={selected === d.id ? 'selected' : ''}>
              <td>{d.id}</td>
              <td>{d.name}</td>
              <td>{d.diagramType}</td>
              <td>v{d.currentVersion}</td>
              <td><button onClick={() => {
                setLayoutMsg(null); setQuality(null); setNodeIds(''); void openVersions(d.id);
              }}>查看版本</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      {selected && versions && (
        <div>
          <h3>{selected} 的版本列表（当前 v{versions.currentVersion}）</h3>
          <div className="toolbar">
            <label>布局 <select value={strategy} onChange={(e) => setStrategy(e.target.value)}>
              {DRAWING_OPTIONS[0][2].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select></label>
            <label>方向 <select value={direction} onChange={(e) => setDirection(e.target.value)}>
              <option value="">沿用当前方向</option>{DRAWING_OPTIONS[1][2].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select></label>
            <input aria-label="局部布局节点 ID" placeholder="节点 ID（留空为全局）" value={nodeIds} onChange={(e) => setNodeIds(e.target.value)} />
            <button className="primary" disabled={busyVersion} onClick={relayout}>{busyVersion ? '重排中…' : '重新布局'}</button>
          </div>
          <QualityPanel quality={quality} />
          {layoutMsg && <p className="hint">{layoutMsg}</p>}
          <table>
            <thead>
              <tr><th>版本</th><th>来源</th><th>父版本</th><th>SHA-256</th><th>时间</th><th>操作</th></tr>
            </thead>
            <tbody>
              {versions.versions.map((v: any) => (
                <tr key={v.version}>
                  <td>v{v.version}</td>
                  <td>{v.origin}</td>
                  <td>{v.parentVersion ?? '—'}</td>
                  <td><code>{String(v.sha256).slice(0, 16)}…</code></td>
                  <td>{v.createdAt}</td>
                  <td>
                    <a href={api.exportUrl(selected, v.version)} download={`v${v.version}.drawio`}>.drawio</a>
                    {'　'}<button onClick={() => api.quality(selected, v.version)
                      .then(({ data }) => setQuality(data.quality)).catch(setErr)}>质量报告</button>{'　'}
                    {v.version !== versions.currentVersion && (
                      <button onClick={() => rollback(v.version)}>回滚到此版本</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
