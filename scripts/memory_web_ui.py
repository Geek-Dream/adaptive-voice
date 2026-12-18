#!/usr/bin/env python3
"""独立双栏 Web 管理控制台前端渲染器（纯原生 HTML/CSS/JS + 交互式 SVG 神经网图谱，零外部依赖）。"""
from __future__ import annotations

import json
from typing import Any


def _json_for_script(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def render_page(snapshot: dict[str, Any]) -> str:
    snap_json = _json_for_script(snapshot)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Adaptive Memory · 人物肖像与神经网记忆中心</title>
<style>
:root{{
  --bg:#0b1020;--panel:#121931;--card:#17203d;--line:#263258;--line2:#334272;
  --text:#e9eefc;--muted:#9aa8cf;--accent:#5b8cff;--accent2:#38d39f;
  --warn:#f5b74f;--danger:#ff5c72;--purple:#a57bff;--cyan:#39c6e8;
}}
*{{box-sizing:border-box}}
html,body{{margin:0;padding:0;height:100%;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}}
button,input,select,textarea{{font:inherit;color:var(--text)}}
.app{{display:grid;grid-template-columns:248px 1fr;min-height:100vh}}
.rail{{background:#0e1529;border-right:1px solid var(--line);padding:20px 14px;display:flex;flex-direction:column;gap:14px}}
.brand{{padding:6px 10px}}
.brand h1{{margin:0;font-size:17px;letter-spacing:.3px;display:flex;align-items:center;gap:8px}}
.brand p{{margin:4px 0 0;font-size:12px;color:var(--muted)}}
.nav-group{{display:flex;flex-direction:column;gap:6px}}
.nav-btn{{display:flex;align-items:center;justify-content:space-between;width:100%;padding:11px 13px;border:1px solid transparent;border-radius:10px;background:transparent;color:var(--muted);cursor:pointer;text-align:left;transition:.15s}}
.nav-btn:hover{{background:#162040;color:var(--text)}}
.nav-btn.active{{background:linear-gradient(135deg,#1d2d5c,#18244a);border-color:#3a5599;color:#fff;font-weight:600}}
.badge{{font-size:11px;padding:2px 7px;border-radius:999px;background:#222e54;color:#bfd0ff}}
.badge.ok{{background:rgba(56,211,159,.18);color:var(--accent2)}}
.badge.warn{{background:rgba(245,183,79,.18);color:var(--warn)}}
.badge.danger{{background:rgba(255,92,114,.22);color:var(--danger)}}
.rail-card{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;font-size:12px;color:var(--muted)}}
.rail-card strong{{color:var(--text);display:block;margin-bottom:4px}}
.rail-spacer{{flex:1}}
.main{{display:flex;flex-direction:column;min-width:0}}
.topbar{{display:flex;align-items:center;justify-content:space-between;padding:14px 24px;border-bottom:1px solid var(--line);background:#0d1427;position:sticky;top:0;z-index:20}}
.top-left{{display:flex;align-items:center;gap:12px}}
.top-right{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
.pill{{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:999px;background:var(--card);border:1px solid var(--line);font-size:12px;color:var(--muted)}}
.dot{{width:8px;height:8px;border-radius:50%;background:var(--accent2)}}
.dot.off{{background:var(--danger)}}
.content{{padding:22px 24px 64px;max-width:1360px;width:100%}}
.view{{display:none}}.view.active{{display:block}}
.subtabs{{display:flex;gap:8px;margin-bottom:18px;flex-wrap:wrap}}
.subtab{{padding:8px 14px;border-radius:9px;border:1px solid var(--line);background:var(--panel);color:var(--muted);cursor:pointer}}
.subtab.active{{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}}
.subview{{display:none}}.subview.active{{display:block}}
.grid-2{{display:grid;grid-template-columns:1.2fr 1fr;gap:16px}}
.grid-3{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}
@media(max-width:1080px){{.app{{grid-template-columns:1fr}}.grid-2,.grid-3{{grid-template-columns:1fr}}}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:16px}}
.card-head{{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px;flex-wrap:wrap}}
.card-head h2,.card-head h3{{margin:0;font-size:16px}}
.muted{{color:var(--muted);font-size:12.5px}}
.btn{{padding:7px 13px;border-radius:8px;border:1px solid var(--line2);background:#202d54;color:#fff;cursor:pointer;font-size:13px;transition:.15s}}
.btn:hover{{background:#293a6b}}
.btn.primary{{background:var(--accent);border-color:var(--accent)}}
.btn.primary:hover{{background:#4678f5}}
.btn.ok{{background:rgba(56,211,159,.18);border-color:var(--accent2);color:var(--accent2)}}
.btn.danger{{background:rgba(255,92,114,.18);border-color:var(--danger);color:#ff8999}}
.btn:disabled{{opacity:.45;cursor:not-allowed}}
input[type=text],input[type=number],select,textarea{{width:100%;padding:8px 10px;border-radius:8px;border:1px solid var(--line2);background:#0f172e;color:var(--text)}}
textarea{{min-height:84px;resize:vertical}}
.field{{margin-bottom:12px}}
.field label{{display:block;font-size:12px;color:var(--muted);margin-bottom:5px}}
.row{{display:flex;gap:10px;align-items:center;flex-wrap:wrap}}
.switch{{display:inline-flex;align-items:center;gap:8px;cursor:pointer;user-select:none}}
.switch input{{width:16px;height:16px;accent-color:var(--accent)}}
.graph-wrap{{position:relative;height:430px;background:radial-gradient(circle at 50% 45%,#142044,#0a0f20);border:1px solid var(--line);border-radius:10px;overflow:hidden}}
svg#neural-svg{{width:100%;height:100%;display:block}}
.graph-legend{{display:flex;gap:10px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:8px}}
.legend-item{{display:inline-flex;align-items:center;gap:5px}}
.legend-dot{{width:10px;height:10px;border-radius:50%;display:inline-block}}
.list-item{{border:1px solid var(--line);border-radius:10px;padding:13px;background:#121b34;margin-bottom:10px}}
.list-item-head{{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap}}
.list-item-title{{font-weight:600;font-size:14.5px}}
.list-item-body{{margin:8px 0;white-space:pre-wrap;color:#cfd9f7;font-size:13px}}
.note-box{{background:rgba(245,183,79,.1);border-left:3px solid var(--warn);padding:8px 10px;border-radius:6px;margin-top:8px;font-size:12px}}
.alert-bar{{background:rgba(255,92,114,.14);border:1px solid var(--danger);border-radius:10px;padding:12px 14px;margin-bottom:16px;display:none}}
.alert-bar.show{{display:block}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th,td{{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left}}
th{{color:var(--muted);font-weight:500}}
.modal-mask{{position:fixed;inset:0;background:rgba(4,7,18,.78);display:none;align-items:center;justify-content:center;z-index:100;padding:16px}}
.modal-mask.show{{display:flex}}
.modal{{background:var(--panel);border:1px solid var(--line2);border-radius:14px;max-width:540px;width:100%;padding:22px;box-shadow:0 24px 64px rgba(0,0,0,.55)}}
.danger-modal{{border:2px solid var(--danger)}}
.danger-icon{{width:44px;height:44px;border-radius:50%;background:rgba(255,92,114,.2);border:2px solid var(--danger);color:var(--danger);font-size:24px;font-weight:800;display:flex;align-items:center;justify-content:center;flex-shrink:0}}
.toast{{position:fixed;right:22px;bottom:22px;background:#1d2b57;border:1px solid var(--accent);padding:10px 15px;border-radius:9px;box-shadow:0 10px 28px rgba(0,0,0,.4);display:none;z-index:120}}
.toast.show{{display:block}}
</style>
</head>
<body>
<div class="app">
  <aside class="rail">
    <div class="brand">
      <h1>🧠 Adaptive Memory</h1>
      <p>零 MCP · 纯文件神经网记忆系统</p>
    </div>
    <div class="nav-group">
      <button class="nav-btn active" data-nav="portrait" onclick="switchMain('portrait')">
        <span>👤 人物肖像与图谱</span>
        <span class="badge" id="nav-nodes-badge">0</span>
      </button>
      <button class="nav-btn" data-nav="memory" onclick="switchMain('memory')">
        <span>🗂️ 全局记忆中心</span>
        <span class="badge" id="nav-mem-badge">0</span>
      </button>
    </div>
    <div class="rail-card">
      <strong>异步队列守护</strong>
      <div id="rail-daemon-info">加载中...</div>
    </div>
    <div class="rail-card">
      <strong>存储路径</strong>
      <div id="rail-storage-dir" style="word-break:break-all"></div>
    </div>
    <div class="rail-spacer"></div>
    <button class="btn danger" onclick="closeConsole()">完成并关闭 Web 服务</button>
  </aside>

  <main class="main">
    <header class="topbar">
      <div class="top-left">
        <strong id="page-title">人物肖像与神经网图谱</strong>
        <span class="pill"><span class="dot" id="write-dot"></span><span id="write-pill-txt">读写正常</span></span>
        <span class="pill"><span class="dot" id="portrait-dot"></span><span id="portrait-pill-txt">肖像开启</span></span>
      </div>
      <div class="top-right">
        <button class="btn" onclick="refreshAll()">刷新状态</button>
        <button class="btn ok" onclick="exportBundle()">导出备份 JSON</button>
      </div>
    </header>

    <div class="content">
      <div class="alert-bar" id="global-alert-bar"></div>

      <!-- ===================== 视角 1：人物肖像 ===================== -->
      <section class="view active" id="view-portrait">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>人物肖像总控开关</h2>
              <div class="muted">关闭后立即禁止所有 Agent 记录和注入任何个人生活、健康与人际肖像信息。</div>
            </div>
            <div class="row">
              <label class="switch"><input type="checkbox" id="chk-portrait-enabled" onchange="savePortraitQuick()"><span>开启人物肖像系统</span></label>
              <label class="switch"><input type="checkbox" id="chk-silent-health" onchange="savePortraitQuick()"><span>健康/情绪后台静默记录</span></label>
              <label class="switch"><input type="checkbox" id="chk-late-night" onchange="savePortraitQuick()"><span>凌晨深夜主动关怀</span></label>
              <label class="switch"><input type="checkbox" id="chk-l2-portrait" onchange="onToggleL2Portrait(this)"><span>🔒 允许 L2 高敏肖像</span></label>
            </div>
          </div>
        </div>

        <div class="grid-2">
          <!-- 交互式神经网关系图谱 -->
          <div class="card">
            <div class="card-head">
              <div>
                <h3>神经网关联图谱（可拖拽节点）</h3>
                <div class="muted">记录人际、健康、习惯与项目关联；点击节点查看或删除。</div>
              </div>
              <button class="btn primary" onclick="openNodeModal()">+ 新增节点/关联</button>
            </div>
            <div class="graph-wrap">
              <svg id="neural-svg" viewBox="0 0 700 430"></svg>
            </div>
            <div class="graph-legend">
              <span class="legend-item"><i class="legend-dot" style="background:#5b8cff"></i>用户核心</span>
              <span class="legend-item"><i class="legend-dot" style="background:#38d39f"></i>人际关系</span>
              <span class="legend-item"><i class="legend-dot" style="background:#ff5c72"></i>健康关注</span>
              <span class="legend-item"><i class="legend-dot" style="background:#f5b74f"></i>作息习惯</span>
              <span class="legend-item"><i class="legend-dot" style="background:#a57bff"></i>项目/资料</span>
              <span class="legend-item"><i class="legend-dot" style="background:#39c6e8"></i>其他事件</span>
            </div>
            <div id="node-inspector" class="list-item" style="margin-top:12px;display:none"></div>
          </div>

          <!-- 核心画像编辑 -->
          <div class="card">
            <div class="card-head">
              <h3>L0 / L1 个人档案与关怀设定</h3>
              <button class="btn primary" onclick="savePortraitProfile()">保存画像</button>
            </div>
            <div class="field"><label>固定称呼</label><input type="text" id="p-nickname"></div>
            <div class="field"><label>职业/角色定位</label><input type="text" id="p-role"></div>
            <div class="field"><label>语言与沟通风格</label><textarea id="p-style"></textarea></div>
            <div class="field"><label>工作与协作铁律</label><textarea id="p-rules"></textarea></div>
            <div class="row">
              <div class="field" style="flex:1"><label>深夜关怀开始（小时 0-23）</label><input type="number" id="p-night-start" min="0" max="23"></div>
              <div class="field" style="flex:1"><label>深夜关怀结束（小时 0-23）</label><input type="number" id="p-night-end" min="0" max="23"></div>
            </div>
            <div class="field"><label>关怀触发规则说明</label><textarea id="p-care-guide"></textarea></div>
          </div>
        </div>

        <!-- 按 Agent 细粒度授权矩阵 -->
        <div class="card">
          <div class="card-head">
            <div>
              <h3>按 Agent 肖像权限隔离矩阵</h3>
              <div class="muted">精准控制 Codex / Claude / Antigravity / OpenCode 等每个 Agent 能否访问肖像及最高敏感等级。</div>
            </div>
            <button class="btn primary" onclick="saveAgentAcl()">保存 Agent 权限</button>
          </div>
          <table>
            <thead>
              <tr><th>Agent</th><th>开放肖像</th><th>最高授权等级</th><th>允许深夜健康关怀</th><th>允许后台静默采集</th><th>允许 L2 高敏</th></tr>
            </thead>
            <tbody id="acl-tbody"></tbody>
          </table>
        </div>

        <!-- V2 可选扩展行为采集插件（独立隔离） -->
        <div class="card">
          <div class="card-head">
            <div>
              <h3>可选高级行为采集扩展（独立进程隔离 · 默认关闭）</h3>
              <div class="muted">低权重可选扩展：所有采集器与主记忆系统严格进程隔离，故障不影响核心记忆读写；开启需完成高危倒计时与免责声明确认。</div>
            </div>
          </div>
          <div class="grid-3" id="collectors-grid"></div>
        </div>
      </section>

      <!-- ===================== 视角 2：全局记忆中心 ===================== -->
      <section class="view" id="view-memory">
        <div class="subtabs">
          <button class="subtab active" data-sub="items" onclick="switchSub('items')">📚 多 Agent 共享记忆</button>
          <button class="subtab" data-sub="lessons" onclick="switchSub('lessons')">🛠️ 代码错题本</button>
          <button class="subtab" data-sub="audits" onclick="switchSub('audits')">🧾 防背锅变更账本</button>
          <button class="subtab" data-sub="daemon" onclick="switchSub('daemon')">⚙️ 队列守护 · 符号协议 · 权限</button>
        </div>

        <!-- 子视图 1：多 Agent 共享记忆 -->
        <div class="subview active" id="sub-items">
          <div class="card">
            <div class="row" style="justify-content:space-between">
              <div class="row" style="flex:1">
                <input type="text" id="mem-search" placeholder="搜索标题、正文、标签..." style="max-width:260px" onkeydown="if(event.key==='Enter')loadMemories()">
                <select id="mem-filter-agent" style="max-width:150px" onchange="loadMemories()">
                  <option value="">全部来源 Agent</option>
                  <option value="claude">Claude Code</option>
                  <option value="codex">Codex</option>
                  <option value="antigravity">Antigravity</option>
                  <option value="opencode">OpenCode</option>
                  <option value="manual">手动新增</option>
                </select>
                <select id="mem-filter-status" style="max-width:150px" onchange="loadMemories()">
                  <option value="">全部验证状态</option>
                  <option value="verified">已验证 (verified)</option>
                  <option value="unverified">待验证</option>
                  <option value="disputed">存疑 (有纠错备注)</option>
                </select>
                <button class="btn" onclick="loadMemories()">搜索</button>
              </div>
              <div class="row">
                <button class="btn primary" onclick="openMemModal()">+ 新增记忆</button>
                <button class="btn" onclick="openTrashModal()">回收站 (<span id="trash-cnt">0</span>)</button>
              </div>
            </div>
          </div>
          <div id="mem-list"></div>
        </div>

        <!-- 子视图 2：代码错题本 -->
        <div class="subview" id="sub-lessons">
          <div class="card">
            <div class="card-head">
              <div>
                <h3>代码错题本与已验证优解库</h3>
                <div class="muted">只有勾选「已验证（verified）」的优解才会被高权自动注入给 Agent，杜绝错误记忆污染正确代码。</div>
              </div>
              <button class="btn primary" onclick="openLessonModal()">+ 记录错题/优解</button>
            </div>
            <div id="lessons-list"></div>
          </div>
        </div>

        <!-- 子视图 3：防背锅变更账本 -->
        <div class="subview" id="sub-audits">
          <div class="card">
            <div class="card-head">
              <div>
                <h3>防背锅变更审计账本（独立存储 + 自动锚定 git commit）</h3>
                <div class="muted">平时 0 Token 静默不注入；当你回溯「谁让改的 / 什么时候改的 / 上次 SQL」时秒级命中。</div>
              </div>
              <button class="btn primary" onclick="openAuditModal()">+ 手动记一条留痕</button>
            </div>
            <div class="row" style="margin-bottom:12px">
              <input type="text" id="audit-q" placeholder="搜索要求方（如运维）、SQL、文件、日期..." style="max-width:340px" onkeydown="if(event.key==='Enter')loadAudits()">
              <button class="btn" onclick="loadAudits()">检索留痕</button>
            </div>
            <div id="audits-list"></div>
          </div>
        </div>

        <!-- 子视图 4：队列守护、符号协议与系统控制 -->
        <div class="subview" id="sub-daemon">
          <div class="grid-2">
            <div class="card">
              <div class="card-head">
                <h3>异步队列写入守护（无 MCP · 3 次重试）</h3>
                <div class="row">
                  <button class="btn ok" onclick="daemonCtrl('start')">启动守护</button>
                  <button class="btn danger" onclick="daemonCtrl('stop')">停止守护</button>
                  <button class="btn" onclick="daemonCtrl('flush')">立即消费队列</button>
                </div>
              </div>
              <div id="daemon-stats" class="muted" style="margin-bottom:12px"></div>
              <div class="row" style="margin-bottom:12px">
                <button class="btn" onclick="daemonCtrl('requeue')">重试全部死信任务</button>
                <button class="btn" onclick="daemonCtrl('ack_alerts')">确认清除失败告警</button>
              </div>
              <h4 style="margin:12px 0 8px">最近异步写入审计流</h4>
              <div id="write-events-list" style="max-height:260px;overflow:auto"></div>
            </div>

            <div class="card">
              <div class="card-head">
                <h3>Emoji 写入回显协议（支持部分/全量 [...] 兜底）</h3>
                <button class="btn primary" onclick="saveSymbolConfig()">保存符号配置</button>
              </div>
              <div class="field">
                <label>回显模式</label>
                <select id="sym-mode" onchange="previewSymbols()">
                  <option value="default">默认自定义 Emoji（推荐）</option>
                  <option value="partial_fallback">部分降级（仅勾选的项改用 [...] 兜底，其余保持 Emoji）</option>
                  <option value="bracket_all">全局切换特殊符号（全部使用 [...] 括起来）</option>
                </select>
              </div>
              <div class="row" style="margin-bottom:10px">
                <label class="switch"><input type="checkbox" id="sym-safe-emoji"><span>优先使用跨终端高兼容 Emoji（🔄 / 🔥）</span></label>
                <label class="switch"><input type="checkbox" id="sym-passive-badge"><span>被动写入也显示末尾极简角标</span></label>
              </div>
              <table>
                <thead><tr><th>写入类型</th><th>当前符号</th><th>自定义 Emoji</th><th>单项降级为 [...]</th></tr></thead>
                <tbody id="sym-tbody"></tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h3>全局读写门禁与敏感隐私控制</h3>
              <button class="btn primary" onclick="saveGlobalConfig()">保存全局设置</button>
            </div>
            <div class="row" style="gap:20px">
              <label class="switch"><input type="checkbox" id="cfg-write-enabled"><span>允许写入记忆（取消勾选即进入只读保护模式）</span></label>
              <label class="switch"><input type="checkbox" id="cfg-read-enabled"><span>允许 Hook 自动按需读取召回</span></label>
              <label class="switch"><input type="checkbox" id="cfg-sens-write" onchange="onToggleSensitiveWrite(this)"><span>🔒 允许记录敏感信息（密码/Token 等）</span></label>
              <label class="switch"><input type="checkbox" id="cfg-sens-mask"><span>召回敏感信息时自动局部打码</span></label>
            </div>
          </div>
        </div>
      </section>
    </div>
  </main>
</div>

<!-- 高危倒计时强警告弹窗 -->
<div class="modal-mask" id="danger-modal">
  <div class="modal danger-modal">
    <div class="row" style="align-items:flex-start;flex-wrap:nowrap">
      <div class="danger-icon">!</div>
      <div>
        <h3 id="danger-title" style="margin:0 0 6px;color:var(--danger)">高敏感隐私风险警告</h3>
        <p id="danger-desc" class="muted" style="margin:0;color:#ffd0d7"></p>
      </div>
    </div>
    <div style="margin:16px 0;padding:10px;background:rgba(255,92,114,.1);border-radius:8px">
      <label class="switch"><input type="checkbox" id="danger-ack-chk" onchange="updateDangerConfirmBtn()"><span>我已充分阅读上述高危风险提示，自愿授权并自行承担一切隐私与数据泄露责任。</span></label>
    </div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="cancelDangerModal()">取消</button>
      <button class="btn danger" id="danger-confirm-btn" disabled onclick="confirmDangerModal()">确认开启</button>
    </div>
  </div>
</div>

<!-- 新增/编辑记忆弹窗 -->
<div class="modal-mask" id="mem-modal">
  <div class="modal">
    <h3 id="mem-modal-title" style="margin-top:0">新增记忆</h3>
    <input type="hidden" id="m-id">
    <div class="field"><label>标题</label><input type="text" id="m-title"></div>
    <div class="row">
      <div class="field" style="flex:1"><label>分类</label><input type="text" id="m-category" value="general"></div>
      <div class="field" style="flex:1"><label>来源 Agent</label>
        <select id="m-source">
          <option value="manual">手动新增</option><option value="claude">Claude Code</option>
          <option value="codex">Codex</option><option value="antigravity">Antigravity</option><option value="opencode">OpenCode</option>
        </select>
      </div>
    </div>
    <div class="field"><label>标签（逗号分隔）</label><input type="text" id="m-tags"></div>
    <div class="field"><label>关联项目路径（可选，用于目录精准召回）</label><input type="text" id="m-paths"></div>
    <div class="field"><label>记忆正文</label><textarea id="m-content"></textarea></div>
    <div class="row" style="margin-bottom:12px">
      <label class="switch"><input type="checkbox" id="m-pinned"><span>全局置顶</span></label>
      <label class="switch"><input type="checkbox" id="m-sensitive"><span>🔒 标记为敏感记忆</span></label>
    </div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('mem-modal')">取消</button>
      <button class="btn primary" onclick="submitMemory()">保存</button>
    </div>
  </div>
</div>

<!-- 新增图谱节点弹窗 -->
<div class="modal-mask" id="node-modal">
  <div class="modal">
    <h3 style="margin-top:0">新增神经网节点与关联</h3>
    <div class="field"><label>节点名称（如：用户的兄弟、脂肪肝、dcm-web-v2）</label><input type="text" id="n-label"></div>
    <div class="row">
      <div class="field" style="flex:1"><label>类型</label>
        <select id="n-kind">
          <option value="person">人际关系 (person)</option><option value="health">健康关注 (health)</option>
          <option value="habit">作息习惯 (habit)</option><option value="project">项目/资料 (project)</option>
          <option value="document">文档资料 (document)</option><option value="event">事件 (event)</option>
          <option value="secret">🔒 L2 高敏 (secret)</option>
        </select>
      </div>
      <div class="field" style="flex:1"><label>隐私级别</label>
        <select id="n-level"><option value="L0">L0 通用</option><option value="L1" selected>L1 个人肖像</option><option value="L2">L2 高敏</option></select>
      </div>
    </div>
    <div class="field"><label>关联到已有节点</label><select id="n-link-to"></select></div>
    <div class="field"><label>关系名称（如：亲属、健康关注、负责项目）</label><input type="text" id="n-relation" value="相关于"></div>
    <div class="field"><label>详情摘要</label><textarea id="n-summary"></textarea></div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('node-modal')">取消</button>
      <button class="btn primary" onclick="submitNode()">添加到图谱</button>
    </div>
  </div>
</div>

<!-- 错题本弹窗 -->
<div class="modal-mask" id="lesson-modal">
  <div class="modal">
    <h3 style="margin-top:0">记录代码错题与已验证优解</h3>
    <div class="field"><label>标题</label><input type="text" id="l-title"></div>
    <div class="field"><label>项目路径（可选）</label><input type="text" id="l-proj"></div>
    <div class="field"><label>踩坑特征 / 报错信息</label><textarea id="l-symptom"></textarea></div>
    <div class="field"><label>错误写法（避坑）</label><textarea id="l-bad"></textarea></div>
    <div class="field"><label>已验证更优解法</label><textarea id="l-good"></textarea></div>
    <label class="switch" style="margin-bottom:12px"><input type="checkbox" id="l-verified" checked><span>已实测验证（勾选后才会高权自动注入给 Agent）</span></label>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('lesson-modal')">取消</button>
      <button class="btn primary" onclick="submitLesson()">保存错题</button>
    </div>
  </div>
</div>

<!-- 防背锅留痕弹窗 -->
<div class="modal-mask" id="audit-modal">
  <div class="modal">
    <h3 style="margin-top:0">新增防背锅变更留痕</h3>
    <div class="row">
      <div class="field" style="flex:1"><label>要求方（如：运维张三、王先森、产品）</label><input type="text" id="a-req" value="运维"></div>
      <div class="field" style="flex:1"><label>项目目录（自动采集 git commit）</label><input type="text" id="a-proj"></div>
    </div>
    <div class="field"><label>变更摘要（做了什么改动）</label><textarea id="a-sum"></textarea></div>
    <div class="field"><label>涉及 SQL / 关键产物（可选）</label><textarea id="a-sql"></textarea></div>
    <div class="field"><label>截图路径或参考说明（可选）</label><input type="text" id="a-shot"></div>
    <div class="row" style="justify-content:flex-end">
      <button class="btn" onclick="closeModal('audit-modal')">取消</button>
      <button class="btn primary" onclick="submitAudit()">保存留痕</button>
    </div>
  </div>
</div>

<!-- 回收站弹窗 -->
<div class="modal-mask" id="trash-modal">
  <div class="modal" style="max-width:680px">
    <div class="card-head">
      <h3 style="margin:0">回收站</h3>
      <button class="btn danger" onclick="purgeAllTrash()">清空全部</button>
    </div>
    <div id="trash-list" style="max-height:360px;overflow:auto"></div>
    <div class="row" style="justify-content:flex-end;margin-top:12px">
      <button class="btn" onclick="closeModal('trash-modal')">关闭</button>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
let SNAP = {snap_json};
let graphCoords = {{}};
let dangerCallback = null;
let dangerCancelCb = null;
let dangerTimer = null;
let dangerLeft = 0;

const KIND_COLORS = {{
  user:'#5b8cff', person:'#38d39f', health:'#ff5c72', habit:'#f5b74f',
  project:'#a57bff', document:'#a57bff', preference:'#39c6e8', event:'#39c6e8', secret:'#ff4260'
}};

function $(s){{return document.querySelector(s)}}
function esc(v){{return String(v??'').replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]))}}
function toast(msg){{const t=$('#toast');t.textContent=msg;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2600)}}

async function api(url, opts={{}}){{
  const r = await fetch(url, {{headers:{{'Content-Type':'application/json'}}, ...opts}});
  const d = await r.json();
  if(!r.ok) throw new Error(d.error || '请求失败');
  return d;
}}

function openModal(id){{$('#'+id).classList.add('show')}}
function closeModal(id){{$('#'+id).classList.remove('show')}}

function askDangerConfirm({{title, desc, seconds, onConfirm, onCancel}}){{
  dangerCallback = onConfirm;
  dangerCancelCb = onCancel;
  dangerLeft = Math.max(3, seconds || 5);
  $('#danger-title').textContent = title;
  $('#danger-desc').textContent = desc;
  $('#danger-ack-chk').checked = false;
  clearInterval(dangerTimer);
  updateDangerConfirmBtn();
  openModal('danger-modal');
  dangerTimer = setInterval(()=>{{
    dangerLeft = Math.max(0, dangerLeft - 1);
    updateDangerConfirmBtn();
    if(dangerLeft <= 0) clearInterval(dangerTimer);
  }}, 1000);
}}

function updateDangerConfirmBtn(){{
  const btn = $('#danger-confirm-btn');
  const ack = $('#danger-ack-chk').checked;
  if(dangerLeft > 0){{
    btn.disabled = true;
    btn.textContent = `请认真阅读风险提示 (${{dangerLeft}}s)`;
  }}else{{
    btn.disabled = !ack;
    btn.textContent = '我已确认风险，继续开启';
  }}
}}

function cancelDangerModal(){{
  clearInterval(dangerTimer);
  closeModal('danger-modal');
  if(dangerCancelCb) dangerCancelCb();
}}

function confirmDangerModal(){{
  clearInterval(dangerTimer);
  closeModal('danger-modal');
  if(dangerCallback) dangerCallback();
}}

function switchMain(name){{
  document.querySelectorAll('.nav-btn').forEach(b=>b.classList.toggle('active', b.dataset.nav===name));
  document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active', v.id==='view-'+name));
  $('#page-title').textContent = name==='portrait' ? '人物肖像与神经网图谱' : '全局记忆与多 Agent 协同中心';
  if(name==='memory'){{loadMemories();loadLessons();loadAudits();loadDaemonPanel();}}
}}

function switchSub(name){{
  document.querySelectorAll('.subtab').forEach(b=>b.classList.toggle('active', b.dataset.sub===name));
  document.querySelectorAll('.subview').forEach(v=>v.classList.toggle('active', v.id==='sub-'+name));
  if(name==='items') loadMemories();
  if(name==='lessons') loadLessons();
  if(name==='audits') loadAudits();
  if(name==='daemon') loadDaemonPanel();
}}

function renderTopStatus(){{
  const cfg = SNAP.config || {{}};
  const por = SNAP.portrait || {{}};
  const d = SNAP.daemon || {{}};
  $('#nav-nodes-badge').textContent = (SNAP.counts && SNAP.counts.nodes) || 0;
  $('#nav-mem-badge').textContent = (SNAP.counts && SNAP.counts.memories) || 0;
  $('#trash-cnt').textContent = (SNAP.counts && SNAP.counts.trash) || 0;
  $('#rail-storage-dir').textContent = cfg.storage_dir || '';
  $('#write-dot').className = 'dot' + (cfg.write_enabled ? '' : ' off');
  $('#write-pill-txt').textContent = cfg.write_enabled ? '写入正常' : '只读模式（已停写）';
  $('#portrait-dot').className = 'dot' + (por.portrait_enabled ? '' : ' off');
  $('#portrait-pill-txt').textContent = por.portrait_enabled ? '肖像已开启' : '肖像已关闭';
  const qc = d.queue_counts || {{}};
  $('#rail-daemon-info').innerHTML = `${{d.running ? '🟢 运行中 (PID '+d.pid+')' : '🔴 未运行'}}<br>待消费:${{qc.inbox||0}} · 重试:${{qc.retry||0}} · 死信:${{qc.failed||0}}`;

  const alerts = d.active_alerts || [];
  const bar = $('#global-alert-bar');
  if(alerts.length){{
    bar.classList.add('show');
    bar.innerHTML = `<strong>🚨 检测到 ${{alerts.length}} 条异步记忆写入失败（已重试超过 3 次）</strong>` +
      alerts.slice(0,3).map(a=>`<div style="margin-top:4px;font-size:12.5px">• [${{esc(a.source_agent)}}] ${{esc(a.title)}} — ${{esc(a.error)}}</div>`).join('') +
      `<div style="margin-top:8px"><button class="btn" onclick="switchMain('memory');switchSub('daemon')">前往队列守护处理</button></div>`;
  }}else{{
    bar.classList.remove('show');
  }}
}}

function renderPortrait(){{
  const p = SNAP.portrait || {{}};
  $('#chk-portrait-enabled').checked = !!p.portrait_enabled;
  $('#chk-silent-health').checked = !!p.silent_health_capture;
  $('#chk-late-night').checked = !!p.late_night_care_enabled;
  $('#chk-l2-portrait').checked = !!p.allow_l2_sensitive_portrait;
  const id = p.identity || {{}};
  const hp = p.health_profile || {{}};
  $('#p-nickname').value = id.nickname || '';
  $('#p-role').value = id.role || '';
  $('#p-style').value = id.communication_style || '';
  $('#p-rules').value = id.work_rules || '';
  $('#p-night-start').value = p.late_night_start_hour ?? 0;
  $('#p-night-end').value = p.late_night_end_hour ?? 5;
  $('#p-care-guide').value = hp.care_guidelines || '';

  // Agent ACL 表
  const acl = p.agent_acl || {{}};
  const rows = Object.keys(acl).map(aid=>{{
    const a = acl[aid];
    return `<tr data-acl-agent="${{esc(aid)}}">
      <td><strong>${{esc(aid)}}</strong></td>
      <td><input type="checkbox" class="acl-en" ${{a.enabled?'checked':''}}></td>
      <td><select class="acl-lvl" style="max-width:120px">
        <option value="L0" ${{a.max_level==='L0'?'selected':''}}>L0 基础偏好</option>
        <option value="L1" ${{a.max_level==='L1'?'selected':''}}>L1 生活与健康</option>
        <option value="L2" ${{a.max_level==='L2'?'selected':''}}>L2 高敏全开</option>
      </select></td>
      <td><input type="checkbox" class="acl-care" ${{a.allow_health_care?'checked':''}}></td>
      <td><input type="checkbox" class="acl-silent" ${{a.silent_background_capture?'checked':''}}></td>
      <td><input type="checkbox" class="acl-l2" ${{a.allow_l2_secrets?'checked':''}} onchange="onToggleAgentL2(this,'${{esc(aid)}}')"></td>
    </tr>`;
  }});
  $('#acl-tbody').innerHTML = rows.join('');

  // V2 扩展采集器卡片
  const cols = p.collectors || {{}};
  $('#collectors-grid').innerHTML = Object.values(cols).map(c=>`
    <div class="list-item">
      <div class="list-item-head">
        <div class="list-item-title">${{esc(c.label)}}</div>
        <span class="badge ${{c.enabled?'danger':'warn'}}">${{c.enabled?'已授权开启':'默认关闭'}}</span>
      </div>
      <div class="muted" style="margin:6px 0">${{esc(c.disclaimer)}}</div>
      <div class="row" style="justify-content:space-between;margin-top:8px">
        <span class="muted">独立进程隔离 · 倒计时 ${{c.countdown_sec}}s</span>
        <label class="switch"><input type="checkbox" ${{c.enabled?'checked':''}} onchange="onToggleCollector(this,'${{esc(c.id)}}')"><span>启用</span></label>
      </div>
    </div>
  `).join('');

  renderGraph();
}}

function renderGraph(){{
  const g = SNAP.graph || {{nodes:[], edges:[]}};
  const svg = $('#neural-svg');
  const W = 700, H = 430, cx = W/2, cy = H/2;
  const nodes = g.nodes || [];
  const edges = g.edges || [];
  nodes.forEach((n, idx)=>{{
    if(!graphCoords[n.id]){{
      if(n.id === 'node_user_self'){{ graphCoords[n.id] = {{x:cx, y:cy}}; }}
      else {{
        const ang = (2 * Math.PI * idx) / Math.max(1, nodes.length - 1);
        const r = 135 + (idx % 3) * 32;
        graphCoords[n.id] = {{x: cx + Math.cos(ang)*r, y: cy + Math.sin(ang)*r*0.78}};
      }}
    }}
  }});

  let edgeSvg = edges.map(e=>{{
    const a = graphCoords[e.source], b = graphCoords[e.target];
    if(!a || !b) return '';
    const mx = (a.x+b.x)/2, my = (a.y+b.y)/2;
    return `<g>
      <line x1="${{a.x}}" y1="${{a.y}}" x2="${{b.x}}" y2="${{b.y}}" stroke="#395294" stroke-width="${{Math.min(4, 1+(e.weight||1)*0.4)}}" stroke-opacity="0.75"/>
      <text x="${{mx}}" y="${{my-4}}" fill="#8ea3d9" font-size="10.5" text-anchor="middle">${{esc(e.relation)}}</text>
    </g>`;
  }}).join('');

  let nodeSvg = nodes.map(n=>{{
    const pt = graphCoords[n.id];
    const col = KIND_COLORS[n.kind] || '#39c6e8';
    const r = n.id==='node_user_self' ? 24 : Math.min(20, 12 + (n.weight||1)*0.6);
    return `<g class="g-node" data-nid="${{esc(n.id)}}" style="cursor:grab" onmousedown="startDragNode(event,'${{esc(n.id)}}')" onclick="inspectNode('${{esc(n.id)}}')">
      <circle cx="${{pt.x}}" cy="${{pt.y}}" r="${{r}}" fill="${{col}}" fill-opacity="0.22" stroke="${{col}}" stroke-width="2"/>
      <text x="${{pt.x}}" y="${{pt.y+r+14}}" fill="#e9eefc" font-size="11.5" text-anchor="middle">${{esc(n.label)}}</text>
    </g>`;
  }}).join('');
  svg.innerHTML = edgeSvg + nodeSvg;
}}

let draggingNid = null;
function startDragNode(ev, nid){{ draggingNid = nid; ev.stopPropagation(); }}
window.addEventListener('mousemove', ev=>{{
  if(!draggingNid) return;
  const svg = $('#neural-svg');
  const rect = svg.getBoundingClientRect();
  const x = Math.max(24, Math.min(676, (ev.clientX - rect.left) * (700 / rect.width)));
  const y = Math.max(24, Math.min(406, (ev.clientY - rect.top) * (430 / rect.height)));
  graphCoords[draggingNid] = {{x, y}};
  renderGraph();
}});
window.addEventListener('mouseup', ()=>{{ draggingNid = null; }});

function inspectNode(nid){{
  const n = (SNAP.graph.nodes||[]).find(x=>x.id===nid);
  if(!n) return;
  const box = $('#node-inspector');
  box.style.display = 'block';
  const delBtn = nid==='node_user_self' ? '' : `<button class="btn danger" onclick="deleteNode('${{esc(nid)}}')">删除节点</button>`;
  box.innerHTML = `<div class="list-item-head">
    <div><strong>${{esc(n.label)}}</strong> <span class="badge">${{esc(n.kind)}} · ${{esc(n.level)}}</span> <span class="muted">权重 ${{n.weight}}</span></div>
    ${{delBtn}}
  </div><div class="list-item-body">${{esc(n.summary || '暂无详细说明')}}</div>`;
}}

async function deleteNode(nid){{
  if(!confirm('确定删除该图谱节点及其关联边吗？')) return;
  const r = await api('/api/graph/delete-node', {{method:'POST', body:JSON.stringify({{id:nid}})}});
  SNAP.graph = r.graph;
  $('#node-inspector').style.display='none';
  renderGraph();
  toast('节点已删除');
}}

function openNodeModal(){{
  const sel = $('#n-link-to');
  sel.innerHTML = (SNAP.graph.nodes||[]).map(n=>`<option value="${{esc(n.id)}}">${{esc(n.label)}} (${{esc(n.kind)}})</option>`).join('');
  $('#n-label').value=''; $('#n-summary').value='';
  openModal('node-modal');
}}

async function submitNode(){{
  try{{
    const r = await api('/api/graph/node', {{method:'POST', body:JSON.stringify({{
      label:$('#n-label').value, kind:$('#n-kind').value, level:$('#n-level').value,
      link_to:$('#n-link-to').value, relation:$('#n-relation').value, summary:$('#n-summary').value
    }})}});
    SNAP.graph = r.graph;
    closeModal('node-modal');
    renderGraph();
    toast('✨ 节点与关联已加入神经网图谱');
  }}catch(e){{ toast('失败：'+e.message); }}
}}

async function savePortraitQuick(){{
  const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{
    portrait_enabled: $('#chk-portrait-enabled').checked,
    silent_health_capture: $('#chk-silent-health').checked,
    late_night_care_enabled: $('#chk-late-night').checked
  }})}});
  SNAP.portrait = r.portrait;
  renderTopStatus();
  toast('肖像开关已更新');
}}

function onToggleL2Portrait(el){{
  if(!el.checked){{
    api('/api/portrait', {{method:'POST', body:JSON.stringify({{allow_l2_sensitive_portrait:false}})}}).then(r=>{{SNAP.portrait=r.portrait;toast('已关闭 L2 高敏肖像');}});
    return;
  }}
  el.checked = false;
  askDangerConfirm({{
    title: '🔒 开启 L2 高敏人物肖像风险警告',
    desc: 'L2 级别可能记录账号、登录凭据等高度敏感信息。一旦授权给远端或中转 Agent，可能存在凭据外泄风险。请确认您完全理解并自行承担全部风险。',
    seconds: 8,
    onConfirm: async ()=>{{
      const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{allow_l2_sensitive_portrait:true, l2_disclaimer_accepted_at:new Date().toISOString()}})}});
      SNAP.portrait = r.portrait; el.checked = true; toast('🔒 已授权开启 L2 高敏肖像');
    }},
    onCancel: ()=>{{ el.checked = false; }}
  }});
}}

function onToggleAgentL2(el, aid){{
  if(!el.checked) return;
  el.checked = false;
  askDangerConfirm({{
    title: `🔒 向 ${{aid}} 开放 L2 高敏权限警告`,
    desc: `勾选后，${{aid}} 在对话中可读取 L2 级别敏感肖像。如果该 Agent 走第三方中转接口，敏感内容可能经过中转服务，风险巨大，需由您本人承担。`,
    seconds: 8,
    onConfirm: ()=>{{ el.checked = true; toast(`已勾选 ${{aid}} L2 权限，请点击「保存 Agent 权限」生效`); }},
    onCancel: ()=>{{ el.checked = false; }}
  }});
}}

function onToggleCollector(el, cid){{
  const col = (SNAP.portrait.collectors || {{}})[cid];
  if(!col) return;
  if(!el.checked){{
    api('/api/portrait', {{method:'POST', body:JSON.stringify({{collectors:{{[cid]:{{enabled:false}}}}}})}}).then(r=>{{SNAP.portrait=r.portrait;renderPortrait();toast('已关闭采集扩展');}});
    return;
  }}
  el.checked = false;
  askDangerConfirm({{
    title: `🚨 高危扩展授权：${{col.label}}`,
    desc: col.disclaimer,
    seconds: col.countdown_sec || 8,
    onConfirm: async ()=>{{
      const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{collectors:{{[cid]:{{enabled:true}}}}}})}});
      SNAP.portrait = r.portrait; renderPortrait(); toast('已授权开启扩展采集位（独立隔离）');
    }},
    onCancel: ()=>{{ el.checked = false; }}
  }});
}}

async function savePortraitProfile(){{
  const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{
    identity:{{
      nickname:$('#p-nickname').value, role:$('#p-role').value,
      communication_style:$('#p-style').value, work_rules:$('#p-rules').value
    }},
    late_night_start_hour: Number($('#p-night-start').value||0),
    late_night_end_hour: Number($('#p-night-end').value||5),
    health_profile:{{ care_guidelines: $('#p-care-guide').value }}
  }})}});
  SNAP.portrait = r.portrait;
  toast('个人画像已保存');
}}

async function saveAgentAcl(){{
  const acl = {{}};
  document.querySelectorAll('#acl-tbody tr').forEach(tr=>{{
    const aid = tr.dataset.aclAgent;
    acl[aid] = {{
      enabled: tr.querySelector('.acl-en').checked,
      max_level: tr.querySelector('.acl-lvl').value,
      allow_health_care: tr.querySelector('.acl-care').checked,
      silent_background_capture: tr.querySelector('.acl-silent').checked,
      allow_l2_secrets: tr.querySelector('.acl-l2').checked
    }};
  }});
  const r = await api('/api/portrait', {{method:'POST', body:JSON.stringify({{agent_acl: acl}})}});
  SNAP.portrait = r.portrait;
  toast('按 Agent 肖像隔离权限已保存');
}}

// ===================== 全局记忆库 =====================
async function loadMemories(){{
  const q = encodeURIComponent($('#mem-search').value || '');
  const ag = encodeURIComponent($('#mem-filter-agent').value || '');
  const st = encodeURIComponent($('#mem-filter-status').value || '');
  const res = await api(`/api/memory?q=${{q}}&agent=${{ag}}&status=${{st}}&page_size=50`);
  const list = $('#mem-list');
  if(!res.items.length){{ list.innerHTML = '<div class="card muted">暂无匹配的记忆条目</div>'; return; }}
  list.innerHTML = res.items.map(it=>{{
    const stCls = it.verification_status==='verified' ? 'ok' : (it.verification_status==='disputed' ? 'danger' : '');
    const notesHtml = (it.cross_notes||[]).map(n=>`<div class="note-box">🚨 <strong>${{esc(n.agent)}}</strong> (${{esc(n.at)}}): ${{esc(n.note)}}</div>`).join('');
    return `<div class="list-item">
      <div class="list-item-head">
        <div>
          <span class="list-item-title">${{it.privacy_level==='sensitive'?'🔒 ':''}}${{esc(it.title)}}</span>
          <span class="badge">${{esc(it.source_agent)}}</span>
          <span class="badge ${{stCls}}">${{esc(it.verification_status)}}</span>
          <span class="badge">强化 x${{it.reinforce_count||1}}</span>
          ${{it.global_pinned?'<span class="badge warn">置顶</span>':''}}
        </div>
        <div class="row">
          <button class="btn" onclick="verifyMemoryPrompt('${{esc(it.id)}}')">标为已验证</button>
          <button class="btn danger" onclick="deleteMemory('${{esc(it.id)}}')">移入回收站</button>
        </div>
      </div>
      <div class="list-item-body">${{esc(it.content)}}</div>
      <div class="muted">ID: ${{esc(it.id)}} · 分类: ${{esc(it.category)}} · 标签: ${{esc((it.tags||[]).join(', '))}} · 更新: ${{esc(it.updated_at)}}</div>
      ${{notesHtml}}
    </div>`;
  }}).join('');
}}

function openMemModal(){{
  $('#m-id').value=''; $('#m-title').value=''; $('#m-tags').value=''; $('#m-paths').value=''; $('#m-content').value='';
  $('#m-pinned').checked=false; $('#m-sensitive').checked=false;
  openModal('mem-modal');
}}

async function submitMemory(){{
  try{{
    await api('/api/memory', {{method:'POST', body:JSON.stringify({{
      id: $('#m-id').value || undefined,
      title: $('#m-title').value, category: $('#m-category').value,
      source_agent: $('#m-source').value, tags: $('#m-tags').value,
      scope_paths: $('#m-paths').value, content: $('#m-content').value,
      global_pinned: $('#m-pinned').checked,
      privacy_level: $('#m-sensitive').checked ? 'sensitive' : 'public',
      allow_sensitive: $('#m-sensitive').checked
    }})}});
    closeModal('mem-modal');
    await refreshAll();
    await loadMemories();
    toast('⚡ 记忆已保存并重建倒排索引');
  }}catch(e){{ toast('保存失败：'+e.message); }}
}}

async function verifyMemoryPrompt(id){{
  await api('/api/memory/patch', {{method:'POST', body:JSON.stringify({{id, verification_status:'verified'}})}});
  await loadMemories();
  toast('已标记为实测验证通过');
}}

async function deleteMemory(id){{
  await api('/api/memory/delete', {{method:'POST', body:JSON.stringify({{id}})}});
  await refreshAll();
  await loadMemories();
  toast('已移入回收站');
}}

async function openTrashModal(){{
  const res = await api('/api/memory/trash');
  $('#trash-list').innerHTML = res.items.length ? res.items.map(it=>`
    <div class="list-item">
      <div class="list-item-head">
        <strong>${{esc(it.title)}}</strong>
        <button class="btn ok" onclick="restoreTrash('${{esc(it.id)}}')">恢复</button>
      </div>
      <div class="muted">删除于 ${{esc(it.deleted_at)}}</div>
    </div>`).join('') : '<div class="muted">回收站为空</div>';
  openModal('trash-modal');
}}

async function restoreTrash(id){{
  await api('/api/memory/trash/restore', {{method:'POST', body:JSON.stringify({{id}})}});
  await openTrashModal(); await refreshAll(); await loadMemories();
  toast('已从回收站恢复');
}}

async function purgeAllTrash(){{
  if(!confirm('确定永久清空回收站吗？')) return;
  await api('/api/memory/trash/purge', {{method:'POST', body:JSON.stringify({{all:true}})}});
  await openTrashModal(); await refreshAll();
  toast('回收站已清空');
}}

// ===================== 错题本 & 防背锅账本 =====================
async function loadLessons(){{
  const res = await api('/api/lessons');
  $('#lessons-list').innerHTML = res.items.length ? res.items.map(it=>`
    <div class="list-item">
      <div class="list-item-head">
        <div><strong>${{esc(it.title)}}</strong> <span class="badge ${{it.verified?'ok':'warn'}}">${{it.verified?'已验证(自动避坑)':'待验证'}}</span> <span class="badge">强化 x${{it.reinforce_count||1}}</span></div>
        <button class="btn danger" onclick="deleteLesson('${{esc(it.id)}}')">删除</button>
      </div>
      <div class="list-item-body">❌ 踩坑：${{esc(it.bad_pattern || it.symptom)}}<br>✅ 优解：${{esc(it.good_pattern)}}</div>
      <div class="muted">项目：${{esc(it.project_path || '通用')}} · 更新：${{esc(it.updated_at)}}</div>
    </div>`).join('') : '<div class="muted">暂无代码错题记录</div>';
}}

function openLessonModal(){{ openModal('lesson-modal'); }}
async function submitLesson(){{
  await api('/api/lessons', {{method:'POST', body:JSON.stringify({{
    title:$('#l-title').value, project_path:$('#l-proj').value, symptom:$('#l-symptom').value,
    bad_pattern:$('#l-bad').value, good_pattern:$('#l-good').value, verified:$('#l-verified').checked
  }})}});
  closeModal('lesson-modal'); await loadLessons(); toast('代码错题已保存');
}}
async function deleteLesson(id){{
  await api('/api/lessons/delete', {{method:'POST', body:JSON.stringify({{id}})}});
  await loadLessons(); toast('已删除');
}}

async function loadAudits(){{
  const q = encodeURIComponent($('#audit-q').value || '');
  const res = await api('/api/audits?q='+q);
  $('#audits-list').innerHTML = res.items.length ? res.items.map(it=>`
    <div class="list-item">
      <div class="list-item-head">
        <div><strong>[${{esc(it.date_str)}}] 要求方：${{esc(it.requester)}}</strong> ${{it.git_commit?`<span class="badge">git:${{esc(it.git_branch)}}@${{esc(it.git_commit)}}</span>`:''}}</div>
        <button class="btn danger" onclick="deleteAudit('${{esc(it.id)}}')">删除</button>
      </div>
      <div class="list-item-body">${{esc(it.summary)}}${{it.sql_or_artifact?'\\n产物/SQL：'+esc(it.sql_or_artifact):''}}</div>
      <div class="muted">项目：${{esc(it.project_path||'未填')}} · 截图/参考：${{esc(it.screenshot_ref||'无')}}</div>
    </div>`).join('') : '<div class="muted">暂无防背锅变更留痕</div>';
}}
function openAuditModal(){{ openModal('audit-modal'); }}
async function submitAudit(){{
  await api('/api/audits', {{method:'POST', body:JSON.stringify({{
    requester:$('#a-req').value, project_path:$('#a-proj').value, summary:$('#a-sum').value,
    sql_or_artifact:$('#a-sql').value, screenshot_ref:$('#a-shot').value
  }})}});
  closeModal('audit-modal'); await loadAudits(); toast('防背锅变更留痕已归档');
}}
async function deleteAudit(id){{
  await api('/api/audits/delete', {{method:'POST', body:JSON.stringify({{id}})}});
  await loadAudits(); toast('已删除');
}}

// ===================== 守护、符号协议与全局开关 =====================
async function loadDaemonPanel(){{
  const res = await api('/api/daemon');
  const d = res.daemon || {{}};
  const cfg = res.config || {{}};
  const qc = d.queue_counts || {{}};
  $('#daemon-stats').innerHTML = `状态：<strong>${{d.running?'运行中 PID='+d.pid+' ('+(d.memory_mb||'?')+' MB)':'已停止'}}</strong> · 待消费:${{qc.inbox||0}} · 重试中:${{qc.retry||0}} · 死信:${{qc.failed||0}} · 应急:${{qc.emergency||0}}`;
  $('#write-events-list').innerHTML = (d.recent_events||[]).length ? d.recent_events.map(ev=>`
    <div style="padding:6px 8px;border-bottom:1px solid var(--line);font-size:12.5px">
      <span>${{esc(ev.badge || ev.symbol)}}</span>
      <span class="muted" style="float:right">${{esc(ev.source_agent)}} · ${{esc((ev.at||'').slice(11,19))}}</span>
    </div>`).join('') : '<div class="muted">暂无异步写入记录</div>';

  const sp = cfg.symbol_protocol || {{}};
  $('#sym-mode').value = sp.mode || 'default';
  $('#sym-safe-emoji').checked = !!sp.prefer_safe_emoji;
  $('#sym-passive-badge').checked = !!sp.show_passive_badge;
  const syms = res.symbols || {{}};
  const fbs = new Set(sp.fallback_keys || []);
  $('#sym-tbody').innerHTML = Object.values(syms).map(s=>`
    <tr data-sym-key="${{esc(s.key)}}">
      <td>${{esc(s.label)}}</td>
      <td style="font-size:16px">${{esc(s.symbol)}}</td>
      <td><input type="text" class="sym-custom" value="${{esc((sp.custom_symbols||{{}})[s.key] || s.default_emoji)}}" style="max-width:90px"></td>
      <td><input type="checkbox" class="sym-fb" ${{fbs.has(s.key)?'checked':''}}> <code>${{esc(s.bracket)}}</code></td>
    </tr>`).join('');

  $('#cfg-write-enabled').checked = !!cfg.write_enabled;
  $('#cfg-read-enabled').checked = !!cfg.read_enabled;
  $('#cfg-sens-write').checked = !!cfg.privacy_record_sensitive;
  $('#cfg-sens-mask').checked = !!cfg.sensitive_mask_on_recall;
}}

async function daemonCtrl(action){{
  await api('/api/daemon/control', {{method:'POST', body:JSON.stringify({{action}})}});
  await refreshAll();
  await loadDaemonPanel();
  toast('队列守护指令已执行：'+action);
}}

async function saveSymbolConfig(){{
  const custom = {{}}; const fbs = [];
  document.querySelectorAll('#sym-tbody tr').forEach(tr=>{{
    const k = tr.dataset.symKey;
    const v = tr.querySelector('.sym-custom').value.trim();
    if(v) custom[k] = v;
    if(tr.querySelector('.sym-fb').checked) fbs.push(k);
  }});
  await api('/api/config', {{method:'POST', body:JSON.stringify({{
    symbol_protocol: {{
      mode: $('#sym-mode').value,
      prefer_safe_emoji: $('#sym-safe-emoji').checked,
      show_passive_badge: $('#sym-passive-badge').checked,
      custom_symbols: custom,
      fallback_keys: fbs
    }}
  }})}});
  await loadDaemonPanel();
  toast('符号协议配置已保存并生效');
}}

function onToggleSensitiveWrite(el){{
  if(!el.checked) return;
  el.checked = false;
  askDangerConfirm({{
    title: '🔒 允许记录密码/Token 等敏感信息警告',
    desc: '开启后，记忆系统将允许把密码、Token、密钥写入本地文件，并在调用时带 🔒 符号回显。如果使用第三方中转模型，存在严重泄露风险，请自行承担责任。',
    seconds: 8,
    onConfirm: ()=>{{ el.checked = true; toast('已勾选敏感记录开关，请点击「保存全局设置」生效'); }},
    onCancel: ()=>{{ el.checked = false; }}
  }});
}}

async function saveGlobalConfig(){{
  await api('/api/config', {{method:'POST', body:JSON.stringify({{
    write_enabled: $('#cfg-write-enabled').checked,
    read_enabled: $('#cfg-read-enabled').checked,
    privacy_record_sensitive: $('#cfg-sens-write').checked,
    sensitive_mask_on_recall: $('#cfg-sens-mask').checked
  }})}});
  await refreshAll();
  toast('全局读写与隐私门禁已保存');
}}

async function exportBundle(){{
  const data = await api('/api/memory/export?include_trash=1');
  const blob = new Blob([JSON.stringify(data, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `adaptive-memory-backup-${{new Date().toISOString().slice(0,10)}}.json`;
  a.click();
  toast('📦 已导出完整备份');
}}

async function refreshAll(){{
  SNAP = await api('/api/snapshot');
  renderTopStatus();
  renderPortrait();
}}

async function closeConsole(){{
  try{{ await api('/api/close', {{method:'POST'}}); }}catch(e){{}}
  document.body.innerHTML = '<div style="padding:64px;text-align:center"><h2>本地 Web 配置服务已安全关闭</h2><p style="color:#9aa8cf">异步记忆队列守护按你的设置独立运行，可直接关闭此标签页。</p></div>';
}}

renderTopStatus();
renderPortrait();
</script>
</body>
</html>
"""
