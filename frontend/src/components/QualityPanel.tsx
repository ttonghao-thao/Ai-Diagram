import type { Quality } from '../api';

export function QualityPanel({ quality }: { quality?: Quality | null }) {
  if (!quality) return null;
  const { nodes, edges, matchedShapes, warnings, errors } = quality.counts;
  return (
    <section className="quality" aria-label="图纸质量检查">
      <h3>图纸质量检查</h3>
      {quality.plan && <p>{quality.plan.layoutMode} · {quality.plan.appearance}{quality.plan.templateId && ` · ${quality.plan.templateId}`}</p>}
      <p>{nodes} 个设备 · {edges} 条连接 · {matchedShapes} 项素材匹配 · {warnings} 条提示 · {errors} 个错误</p>
      {quality.routingQuality?.deviceOrLabelCollisions != null && <p>
        线路碰撞估计 {quality.routingQuality.deviceOrLabelCollisions} 处
        {quality.routingQuality.edgeLabelCollisions != null && ` · 标签重叠 ${quality.routingQuality.edgeLabelCollisions} 处`}
        {quality.routingQuality.crossings != null && ` · 交叉 ${quality.routingQuality.crossings} 处`}
      </p>}
      {quality.routing?.attempted ? <p>
        {quality.routing.engine} 已计算 {quality.routing.accepted} 条线路
      </p> : null}
      {quality.visualMetrics && <p>
        设备重叠 {quality.visualMetrics.nodeOverlaps ?? '未测量'} 处 ·
        设备标签重叠估计 {quality.visualMetrics.nodeLabelOverlaps ?? '未测量'} 处 ·
        修正 {quality.repairHistory?.filter(({ accepted }) => accepted).length ?? 0} 轮
      </p>}
      {quality.issues.length > 0 && (
        <details open={errors > 0}>
          <summary>检查明细</summary>
          <ul>
            {quality.issues.map((issue, i) => (
              <li key={i}><b>{issue.code}</b> {issue.message} {issue.relatedIds.join('、')}</li>
            ))}
          </ul>
          {quality.truncated && <p>明细已达到显示上限。</p>}
        </details>
      )}
    </section>
  );
}
