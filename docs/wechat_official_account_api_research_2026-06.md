# 微信公众号订阅号 API 接入 Risk Intel 可行性调研

> 调研日期：2026-06-07
> 状态：仅调研，未开发
> 依据：微信官方文档 + 开放社区 + 开发者实践

---

## 1. 账号与权限前提

### 1.1 订阅号是否可用这些接口

| 接口类别 | 未认证订阅号 | 认证订阅号 | 说明 |
|---------|:----------:|:---------:|------|
| 获取 access_token | ✅ | ✅ | 基础接口，无需认证 |
| 草稿箱 API（draft） | ❌ | ✅ | 需认证 |
| 永久素材管理 | ❌ | ✅ | 需认证 |
| 上传图文内图片（uploadimg） | ❌ | ✅ | 需认证 |
| 发布能力（freepublish） | ❌ | ✅ | 需认证（2025年7月起仅企业认证） |
| 数据统计 API | ❌ | ✅ | 需认证 |
| 临时素材上传 | ✅ | ✅ | 基础接口 |

**核心结论：所有目标接口（草稿箱、素材、发布、统计）均要求订阅号已完成微信认证。**

### 1.2 是否需要认证

**是，必须认证（300元/年）。** 认证后获得的蓝色"V"标识并非仅为了信任背书，而是实际的技术权限门槛。未认证订阅号调用草稿箱/发布接口会返回 `errcode: 48001 api unauthorized`。

### 1.3 是否需要 AppID / AppSecret

**是。** 这两个凭证可以在微信公众平台「设置与开发 → 基本配置」中获取：
- **AppID**：公众号唯一标识，可直接查看
- **AppSecret**：需点击"重置"查看，仅显示一次，需妥善保管

### 1.4 IP 白名单要求

**是，必须配置。** 未配置 IP 白名单会返回 `errcode: 40164 invalid ip`。

配置路径：**设置与开发 → 基本配置 → IP 白名单**
注意事项：
- 配置后最长可能有 10 分钟延迟生效
- 需要管理员微信扫码确认
- 本地开发 IP 频繁变动，建议使用固定公网 IP 的服务器做代理

### 1.5 access_token 获取与刷新机制

| 项目 | 值 |
|------|-----|
| 接口 | `GET https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid=APPID&secret=APPSECRET` |
| 有效期 | 7200 秒（2 小时） |
| 建议刷新策略 | 每 5400 秒（1.5 小时）提前刷新 |
| 新旧过渡期 | 新 token 获取后，旧 token 5 分钟内仍可用 |
| 缓存 | **必须使用中控服务器统一管理**（Redis/数据库），多处刷新会互相覆盖导致失效 |

---

## 2. 草稿箱相关 API

### 2.1 接口列表

| 接口 | 方法 | Endpoint | 说明 |
|------|------|----------|------|
| **新增草稿** | POST | `/cgi-bin/draft/add` | 核心目标接口 |
| 获取草稿详情 | POST | `/cgi-bin/draft/get` | 读取已有草稿 |
| 修改草稿 | POST | `/cgi-bin/draft/update` | 修改已创建的草稿 |
| 删除草稿 | POST | `/cgi-bin/draft/delete` | 删除草稿 |
| 获取草稿列表 | POST | `/cgi-bin/draft/batchget` | 分页获取 |
| 获取草稿总数 | POST | `/cgi-bin/draft/count` | 统计 |
| 草稿箱开关设置 | POST | `/cgi-bin/draft/switch` | 设置/查询开关状态 |

### 2.2 新增草稿核心参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|:----:|------|
| `title` | string | ✅ | 标题，不超过 32 字 |
| `author` | string | ❌ | 作者，不超过 16 字 |
| `digest` | string | ❌ | 摘要，不超过 128 字 |
| `content` | string | ✅ | 正文 HTML，< 20000 字符，< 1MB |
| `content_source_url` | string | ❌ | 阅读原文链接 |
| `thumb_media_id` | string | ✅ | **封面图永久 media_id（必填）** |
| `need_open_comment` | number | ❌ | 0/1，是否打开评论 |
| `only_fans_can_comment` | number | ❌ | 0/1，仅粉丝可评论 |

### 2.3 关键确认点

| 问题 | 答案 |
|------|------|
| 是否支持新增草稿？ | ✅ 支持，`POST /cgi-bin/draft/add` |
| 是否支持上传封面图？ | ✅ 需通过 `add_material?type=thumb` 上传永久缩略图获取 `thumb_media_id` |
| 是否支持上传图文内容中的图片？ | ✅ 通过 `uploadimg` 接口上传，返回的 URL 嵌入 content 的 HTML 中 |
| HTML 内容格式限制？ | ✅ 支持 HTML，< 20000 字符，< 1MB。**不支持纯 Markdown** |
| 是否支持多图文？ | ✅ `articles` 字段是数组，可传多条 |
| 是否能返回 draft/media_id？ | ✅ 返回 `media_id`（即 draft_id） |
| 是否能在后台继续编辑和发布？ | ✅ 草稿创建后可在公众平台后台继续编辑和手动发布 |
| 订阅号是否可用？ | ❌ 仅**认证订阅号**可用 |

---

## 3. 素材相关 API

### 3.1 三种图片上传路径对比

| 特性 | 临时素材 | 永久素材（封面图） | 图文内图片（uploadimg） |
|------|---------|-----------------|----------------------|
| 接口 | `/cgi-bin/media/upload` | `/cgi-bin/material/add_material` | `/cgi-bin/media/uploadimg` |
| 格式 | jpg/png/gif/bmp | bmp/png/jpeg/jpg/gif | **仅 jpg/png** |
| 大小限制 | 图片 2M | 图片 2M（缩略图 64KB） | **1MB 以下** |
| 有效期 | **3 天** | 永久 | 永久（URL 长期有效） |
| 返回 | media_id | media_id（图片类型额外返回 url） | **图片永久 URL** |
| 占用素材库额度 | 不占用 | 占用（上限 100,000） | **不占用** |
| 后台可见 | 否 | 是 | 否 |
| 可用于封面图 | ❌（临时 media_id 无效） | ✅ `thumb_media_id` 必须用此 | ❌（仅用于正文） |
| 可用于正文图片 | ❌ | ✅ | ✅ |

### 3.2 封面图（thumb_media_id）关键限制

- **必须使用永久素材的 media_id**，不能使用临时素材
- 上传缩略图时 `type=thumb`，要求：
  - 文件大小 ≤ **64KB**
  - 格式：JPG（部分文档要求）
- 流程：`add_material?type=thumb` → 获得 `media_id` → 在 `draft/add` 中使用

### 3.3 图文内图片（uploadimg）关键限制

- 接口：`POST /cgi-bin/media/uploadimg?access_token=ACCESS_TOKEN`
- 格式：**仅 jpg/png**
- 大小：**1MB 以下**
- 返回：图片永久 URL（格式 `http://mmbiz.qpic.cn/...`）
- **URL 仅在腾讯系域名下有效**，外部使用会被屏蔽
- 不占用素材库 100,000 限制
- 不可在后台素材管理中查看

### 3.4 对 Risk Intel 的影响

Risk Intel 目前生成 `cover.png` 和 `insight.png`。需要确认：
- `cover.png` 作为封面图：**需要 ≤ 64KB，JPG 格式**（需转换）
- `insight.png` 作为正文图片：**需要 ≤ 1MB，png 格式**（通常满足）
- 如果图片过大，需在本地压缩后再上传

---

## 4. 发布相关 API（仅调研）

### 4.1 发布能力接口

| 接口 | 方法 | Endpoint |
|------|------|----------|
| 提交发布 | POST | `/cgi-bin/freepublish/submit` |
| 查询发布状态 | POST | `/cgi-bin/freepublish/get` |
| 删除发布 | POST | `/cgi-bin/freepublish/delete` |
| 获取已发布列表 | POST | `/cgi-bin/freepublish/batchget` |

### 4.2 订阅号是否受限制

**重要：2025年7月起，微信收紧了发布接口权限。**

| 账号类型 | freepublish/submit 权限 |
|---------|:---------------------:|
| 个人主体订阅号 | ❌ 无权限 |
| 企业主体未认证订阅号 | ❌ 无权限 |
| 企业主体已认证订阅号 | ✅ 有权限 |
| 不支持认证的账号类型 | ❌ 无权限 |

未认证调用报错：`errcode: 48001 api unauthorized`

### 4.3 发布前是否需要人工确认

- **API 发布**：`freepublish/submit` 提交后草稿会自动从草稿箱移除并直接发布，**不需要人工确认**
- **草稿箱发布**：通过 API 创建草稿后，可以在公众号后台人工审核后再手动发布

### 4.4 自动发布的合规风险

**自动发布的主要风险：**

1. **内容质量责任**：AI 生成内容未经人工审核直接发布，违反《互联网用户公众账号信息服务管理规定》中关于内容审核的要求
2. **违规内容风险**：AI 生成内容可能包含不准确、不完整或违规信息
3. **账号处罚**：一旦发布违规内容，账号可能被限制功能、暂停更新、甚至封禁
4. **真实性要求**：伪造原创属性、虚假信息等均明确违规

**合规建议**：即使技术可行，也应当保持"API 创建草稿 + 人工审核发布"的流程，而非完全自动发布。

---

## 5. 数据统计 API

### 5.1 图文分析接口列表

| 接口 | Endpoint | 说明 |
|------|----------|------|
| 图文群发每日数据 | `/datacube/getarticlesummary` | 某天群发文章的阅读/分享/收藏当日数据 |
| 图文群发总数据 | `/datacube/getarticletotal` | 群发日起的总量统计（最多 7 天） |
| 图文阅读分时数据 | `/datacube/getuserreadhour` | 按小时统计阅读 |
| 图文转发概况 | `/datacube/getusershare` | 分享转发（最多 7 天） |
| 图文转发分时 | `/datacube/getusersharehour` | 按小时统计转发 |
| **发表内容每日阅读（推荐）** | `/datacube/getarticleread` | 新接口，推荐使用 |
| **发表内容每日分享（推荐）** | `/datacube/getarticleshare` | 新接口，推荐使用 |
| 发表内容概况总数据 | `/datacube/getbizsummary` | 圈选日期内的汇总概览 |

### 5.2 关键返回字段

| 字段 | 含义 |
|------|------|
| `int_page_read_user` | 图文页阅读人数 |
| `int_page_read_count` | 图文页阅读次数 |
| `ori_page_read_user` | 原文页阅读人数 |
| `ori_page_read_count` | 原文页阅读次数 |
| `share_user` | 分享人数 |
| `share_count` | 分享次数 |
| `add_to_fav_user` | 收藏人数 |
| `add_to_fav_count` | 收藏次数 |
| `user_source` | 来源渠道（会话/好友/朋友圈/历史消息/搜一搜等） |

### 5.3 数据回流可行性

| 需求 | 是否可行 | 备注 |
|------|:-------:|------|
| 阅读量 | ✅ | 通过 `getarticleread` 获取 |
| 分享 | ✅ | 通过 `getarticleshare` 获取 |
| 收藏 | ✅ | 在 `getarticleread` 返回中 |
| 在看/点赞 | ❌ 需确认 | "在看"数据可能需通过用户来源分析间接获取 |
| 图文分析数据 | ✅ | 完整支持 |
| 数据延迟 | ⚠️ | 建议每天上午 8 点后查询前一天数据 |
| 时间范围 | ⚠️ | 仅保存 2014-12-01 之后的数据 |
| 最小统计阈值 | ⚠️ | 阅读+分享+收藏合计 ≥ 3 才会返回数据 |

**订阅号数据统计 API 限制**：**仅认证订阅号可用**。

---

## 6. Risk Intel 可行链路设计

### 方案 A：手动方案

```
Risk Intel 生成 md/png → 人工复制到公众号后台
```

| 维度 | 评估 |
|------|------|
| 技术难度 | 无。完全人工操作 |
| 风险 | 无技术风险 |
| 当前是否值得做 | 无需开发，直接可用 |
| 需要凭证 | 不需要 |
| 失败点 | 无 |
| 效率 | 低。每次需手动复制粘贴、上传图片、编辑排版 |

### 方案 B：半自动方案（推荐）

```
Risk Intel 生成 → 上传封面图（add_material）→ 上传正文图片（uploadimg）→
替换图片 URL → 创建公众号草稿（draft/add）→ 人工后台确认发布
```

| 维度 | 评估 |
|------|------|
| 技术难度 | 中等。需处理 access_token 管理、图片上传、HTML 内容组装 |
| 风险 | 低。草稿创建后人工审核，不自动发布，合规风险可控 |
| 当前是否值得做 | ✅ **建议做** |
| 需要凭证 | AppID + AppSecret + IP 白名单 + 微信认证（300元/年） |
| 失败点 | access_token 过期、图片超限、封面图 > 64KB、正文 > 20000 字符 |

**具体流程：**

1. Risk Intel 生成 `wechat_draft.md`（Markdown 格式）
2. 读取 `cover.png`，通过 `add_material?type=thumb` 上传（若 > 64KB 需压缩）
3. 读取 `insight.png` 或正文中的图片，通过 `uploadimg` 上传
4. 将 `wechat_draft.md` 中的 Markdown 转换为 HTML
5. 将正文中的图片引用替换为微信返回的 URL
6. 调用 `draft/add` 创建草稿，获得 `media_id`
7. 人工登录公众号后台，在草稿箱中找到草稿，审核后手动发布

### 方案 C：自动方案（不建议）

```
Risk Intel 生成 → 上传图片 → 创建草稿（draft/add）→ 自动发布（freepublish/submit）
```

| 维度 | 评估 |
|------|------|
| 技术难度 | 中高。在半自动基础上增加发布接口调用 |
| 风险 | **高合规风险。** AI 生成内容未经审核直接发布违反网信办规定 |
| 当前是否值得做 | ❌ **不建议** |
| 需要凭证 | 同上 + 企业主体认证订阅号（个人号 2025 年 7 月起已不可用） |
| 失败点 | 内容违规风险、账号处罚风险、个人号无权限 |

### 方案决策矩阵

| 对比维度 | 手动方案 A | 半自动方案 B | 自动方案 C |
|---------|:---------:|:----------:|:---------:|
| 开发成本 | 0 | 中（约 2-3 天） | 高（约 3-5 天） |
| 运维成本 | 高（每次手动） | 低 | 极低 |
| 合规风险 | 无 | 低 | **高** |
| 技术风险 | 无 | 低（草稿可撤回） | 中（发布不可撤回） |
| 全年成本 | 人工时间 | 300元认证费 + 开发 | 300元认证费 + 开发 |
| 对 Risk Intel 增益 | 低 | **高** | 中 |
| 总评分 | ★★☆☆☆ | ★★★★★ | ★★☆☆☆ |

---

## 7. 输出推荐

### 7.1 当前阶段是否应该接入微信公众号 API？

**是的，应该接入，但仅限于方案 B（半自动方案）。**

理由：
1. Risk Intel 已具备完整的内容生产能力（`wechat_draft.md`、`cover.png`、`insight.png`）
2. 目前每次推送需人工做复制粘贴的脏活，半自动化可将效率提升 80%
3. 草稿箱 API 成熟稳定，风险可控
4. 认证费用仅 300 元/年，性价比极高
5. 数据统计 API 可打通阅读-分享-收藏分析闭环

### 7.2 如果接入，应该先做什么？

优先级排序：

| 优先级 | 模块 | 收益 | 难度 | 建议 |
|:------:|------|:----:|:----:|------|
| **P0** | **图片上传**（uploadimg + cover） | 解决图片搬运痛点 | 低 | **先做** |
| **P1** | **草稿箱 API**（draft/add） | 端到端草稿自动创建 | 中 | **核心目标** |
| **P2** | **数据回流**（数据统计 API） | 量化内容效果 | 中 | 草稿流程稳定后再做 |
| **P3** | **自动发布**（freepublish/submit） | 全自动化 | 高 | **暂不考虑** |

### 7.3 具体接入建议

**第一阶段（P0）：图片上传**
- 将 `cover.png` 压缩至 64KB 以内转为 JPG，通过 `add_material?type=thumb` 上传
- 将 `insight.png` 通过 `uploadimg` 上传获取临时 URL
- 验证图片 URL 在微信生态内的可用性

**第二阶段（P1）：草稿自动创建**
- 将 `wechat_draft.md` 转换为 HTML
- 将正文图片引用替换为 uploadimg 返回的 URL
- 调用 `draft/add` 创建草稿
- 返回 `media_id`，方便人工在后台定位

**第三阶段（P2）：数据回流**
- 每日自动拉取已发布文章的数据（阅读量、分享、收藏）
- 将数据写入 Risk Intel 的 knowledge graph
- 形成"生成 → 推送 → 分析 → 优化"闭环

### 7.4 前提条件清单

在启动开发前，需要先准备好：

- [ ] 微信公众号完成微信认证（300元/年）
- [ ] 获取 AppID 和 AppSecret
- [ ] 配置服务器 IP 白名单
- [ ] 搭建 access_token 中控缓存服务
- [ ] 确认封面图（cover.png）能否压缩至 64KB JPG
- [ ] 确认 insight.png 大小是否在 1MB 以内

---

## 8. 参考资料

- 微信订阅号开发指南：https://developers.weixin.qq.com/doc/subscription/guide/dev/
- 草稿箱产品文档：https://developers.weixin.qq.com/doc/subscription/guide/product/draft.html
- 新增草稿 API：https://developers.weixin.qq.com/doc/subscription/api/draftbox/draftmanage/api_draft_add
- 素材管理产品文档：https://developers.weixin.qq.com/doc/subscription/guide/product/asset.html
- 上传图文内图片 API：https://developers.weixin.qq.com/doc/subscription/api/material/permanent/api_uploadimage
- 发布能力产品文档：https://developers.weixin.qq.com/doc/subscription/guide/product/publish.html
- 数据统计接口介绍：https://developers.weixin.qq.com/doc/subscription/guide/product/analysis_data/analysis_data.html
- 图文阅读概况数据 API：https://developers.weixin.qq.com/doc/subscription/api/wedata/news/api_getuserread.html
- 微信开放社区 - 草稿箱权限讨论：https://developers.weixin.qq.com/community/minihome/doc/000a80660141289144b4b9d4b6bc00
- 互联网用户公众账号信息服务管理规定：https://www.cac.gov.cn/2021-01/22/c_1612887880656609.htm
