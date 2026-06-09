# 微信公众号 Markdown 排版调研

> 调研日期：2026-06-09
> 调研对象：doocs/md — 微信公众号 Markdown 编辑器
> 仓库：https://github.com/doocs/md

---

## 一、项目概况

| 项目 | 信息 |
|------|------|
| 名称 | doocs/md |
| Star | ~11.7k |
| 许可 | WTFPL（自由使用） |
| 技术栈 | React + Next.js |
| 定位 | 专为微信公众号排版设计的 Markdown 编辑器 |

### 官方在线版

- https://md.doocs.org

---

## 二、核心能力

| 能力 | 支持情况 |
|------|---------|
| Markdown → 微信公众号富文本 | ✅ 核心功能 |
| 一键复制公众号格式 | ✅ 支持复制 HTML 到剪贴板 |
| 代码高亮 | ✅ 30+ 主题 |
| 数学公式 | ✅ LaTeX + Mermaid |
| 图床 | ✅ 9+ 图床（GitHub/阿里云OSS/腾讯云COS等） |
| 主题定制 | ✅ 自定义 CSS |
| 本地草稿 | ✅ 浏览器本地存储 |
| 多平台导出 | ❌ 仅微信公众号 |

---

## 三、部署方式

### 方式 1：Docker（推荐）
```bash
docker run -d -p 8080:80 doocs/md:latest
```
启动后访问 http://localhost:8080

### 方式 2：npm CLI
```bash
npm i -g @doocs/md-cli
md-cli
```
启动后访问 http://127.0.0.1:8800/md/

### 方式 3：源码
```bash
git clone https://github.com/doocs/md.git
cd md
npm install
npm start
```

---

## 四、命令行调用能力

**结论：不支持纯命令行/headless 模式。**

- `md-cli` 启动的是一个 Web 服务器，不是转换器
- 没有提供 `md-cli convert file.md --output wechat.html` 这样的命令行转换接口
- 所有排版转换操作在浏览器中完成（用户复制 Markdown → 粘贴到编辑器 → 点击复制公众号格式）
- 没有暴露 API 端点用于 HTTP 请求转换

### 替代方案

对于"脚本化"需求，有几种方案：

| 方案 | 可行性 | 说明 |
|------|--------|------|
| 用 Python 自建转换器 | ✅ 可行 | 写一个简单的 markdown→wechat HTML 转换器，处理基础样式即可 |
| 启动 md.doocs 后用 Selenium 操作 | ⚠️ 太重 | 需要安装浏览器驱动，不稳定 |
| 用户手动粘贴到 md.doocs | ✅ 推荐 | 当本地转换效果不满足时，作为手动增强方案 |
| Puppeteer 截图 | ❌ 不需要 | 我们是文字排版，不是截图 |

---

## 五、集成建议

### 推荐方案：双层策略

**第一层：本地 Python 转换（快速、无依赖）**

```
markdown 文件
  → format_wechat.py
  → outputs/wechat_ready.html
  → outputs/wechat_copy_guide.md
```

覆盖基础样式：
- 标题（h2/h3 作为微信可用标题，h1 转为段前大号加粗）
- 加粗、斜体、引用
- 有序/无序列表
- 代码块（转为微信代码样式）
- 段距（前后 1em）

**第二层：md.doocs 增强（可选、人工）**

当本地转换效果不满足时（如代码高亮、表格、数学公式）：

```
1. 打开 https://md.doocs.org
2. 粘贴原始 Markdown
3. 点击"复制" → 粘贴到公众号编辑器
4. 手动微调
```

### 为什么不直接依赖 md.doocs 网页

1. 无法自动在后台调用 — 需要打开浏览器
2. 网络不稳定时不可用
3. 对于纯文字文章（无代码、无公式），本地转换足够
4. 保持工具链独立性

---

## 六、输出格式

### wechat_ready.html

```html
<!-- 基本结构 -->
<section style="padding: 0 1em;">
  <h2>标题（段前距）</h2>
  <p><strong>加粗文字</strong></p>
  <blockquote><p>引用内容</p></blockquote>
  <ul><li>列表项</li></ul>
  <ol><li>有序列表</li></ol>
  <pre><code>代码块</code></pre>
  <hr>
</section>
```

### 样式原则

- 不追求花哨
- 不搞边框背景色
- 只用：字号、加粗、颜色（#333 正文 / #888 辅助）
- 段距：上下 0.5em
- 引用：左侧灰色竖线 + 灰色文字
- 代码块：浅灰背景 + 等宽字体

---

## 七、结论

| 项目 | 结论 |
|------|------|
| 是否可本地部署 | ✅ 可（Docker/npm/源码） |
| 是否可命令行调用 | ❌ 不支持 headless 转换 |
| 是否开源 | ✅ 是，WTFPL 许可 |
| 是否适合嵌入工具链 | ⚠️ 部分适合（人工操作步骤可用） |
| 推荐集成方式 | 本地 Python 转换 + 人工 md.doocs 增强 |
