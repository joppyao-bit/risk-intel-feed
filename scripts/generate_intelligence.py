#!/usr/bin/env python3
"""
Intelligence Generation Layer v1 — Rule-based template filling engine.

Converts Knowledge Events (structured JSON) → human-readable intelligence briefs
in 4 formats. No LLM API calls — the structured event data is the source of truth.

Usage:
    python3 scripts/generate_intelligence.py --event <path> [--all | --format <fmt>]
    python3 scripts/generate_intelligence.py --event <path> --all --output-dir intelligence/outputs/
    python3 scripts/generate_intelligence.py --event <path> --format analyst
    python3 scripts/generate_intelligence.py --event <path> --json-output
"""

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SITE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = SITE_DIR / "intelligence" / "templates"
INTELLIGENCE_DIR = SITE_DIR / "intelligence"

# ─── Human-readable mapping for affected party enums ───────────────────────

AFFECTED_PARTY_LABELS = {
    "money_services_business": "汇款公司/MSB",
    "bank": "银行",
    "payment_service_provider": "支付服务商",
    "crypto_exchange": "加密货币交易所",
    "fintech": "金融科技公司",
    "merchant": "商户",
    "consumer": "消费者",
    "non_bank_financial_institution": "非银行金融机构",
    "insurance_company": "保险公司",
    "securities_firm": "证券公司",
    "card_acquiring_bank": "收单银行",
    "all_market_participants": "全市场参与者",
    "all_financial_institutions": "所有金融机构",
    "central_bank": "中央银行",
    "regulatory_body": "监管机构",
    "virtual_asset_service_provider": "虚拟资产服务商",
    "money_transmitter": "汇款机构",
    "money_service_business": "汇款服务商",
    "payment_institution": "支付机构",
    "exchange": "交易所",
}

PRODUCT_LABELS = {
    "cross_border_remittance": "跨境汇款",
    "virtual_asset": "虚拟资产",
    "e_money": "电子货币",
    "stablecoin": "稳定币",
    "foreign_exchange": "外汇兑换",
    "trade_finance": "贸易融资",
    "mobile_payment": "移动支付",
    "bnpl": "先买后付",
    "card_acquiring": "卡收单",
    "payment_services": "支付服务",
    "remittance_services": "汇款服务",
    "digital_asset": "数字资产",
    "pos_services": "POS服务",
}

CHANNEL_LABELS = {
    "bank_transfer": "银行转账",
    "crypto_exchange_platform": "加密货币交易平台",
    "mobile_wallet": "移动钱包",
    "card_payment": "卡支付",
    "open_banking_api": "开放银行API",
    "agent_network": "代理网络",
    "atm": "ATM",
    "online_payment": "在线支付",
    "pos_terminal": "POS终端",
    "peer_to_peer": "P2P转账",
    "cross_border_wire": "跨境电汇",
    "remittance_channel": "汇款渠道",
}

URGENCY_LABELS = {
    "immediate": "紧急",
    "short_term": "短期关注",
    "medium_term": "中期关注",
    "long_term": "长期关注",
    "informational": "参考信息",
}

RISK_TYPE_LABELS = {
    "regulatory_penalty": "监管处罚风险",
    "licensing_restriction": "牌照限制风险",
    "market_access_restriction": "市场准入限制",
    "operational_risk": "运营风险",
    "reputation_risk": "声誉风险",
    "aml_risk": "反洗钱风险",
    "sanctions_risk": "制裁合规风险",
    "compliance_cost_increase": "合规成本上升",
    "legal_exposure": "法律风险敞口",
    "financial_loss": "财务损失风险",
    "operational_disruption": "运营中断风险",
    "systemic_risk": "系统性风险",
}

ACTION_TYPE_LABELS = {
    "update_sanctions_screening": "更新制裁筛查名单",
    "update_aml_program": "更新反洗钱合规计划",
    "update_kyc_cdd_policy": "更新KYC/CDD政策",
    "update_transaction_monitoring_rules": "更新交易监控规则",
    "conduct_impact_assessment": "开展影响评估",
    "review_partner_agreements": "审查合作伙伴协议",
    "file_regulatory_filing": "提交监管备案",
    "engage_counsel": "咨询法律顾问",
    "train_staff": "开展员工培训",
    "review_license_application": "审查牌照申请要求",
    "adjust_pricing_fee_structure": "调整定价和费率结构",
    "update_terms_of_service": "更新服务条款",
    "enhance_due_diligence": "加强尽职调查",
    "implement_travel_rule": "实施Travel Rule合规",
    "monitor_sanctions_updates": "跟踪制裁名单更新",
    "update_compliance_manual": "更新合规手册",
}

COUNTRY_LABELS = {
    "US": "美国",
    "CN": "中国",
    "SG": "新加坡",
    "IN": "印度",
    "UK": "英国",
    "EU": "欧盟",
    "HK": "香港",
    "JP": "日本",
    "AU": "澳大利亚",
}

EVENT_TYPE_HEADLINES = {
    "enforcement_action": "执法行动",
    "rulemaking": "规则制定",
    "guidance": "监管指引",
    "market_structure": "市场结构变化",
    "supervisory_statement": "监管声明",
    "consultation": "征求意见",
    "payment_operations": "支付规则变更",
    "stablecoin_settlement": "稳定币监管",
    "kyc_aml_update": "KYC/AML更新",
    "regulatory_signal": "监管信号",
    "industry_update": "行业动态",
    "policy_change": "政策变更",
}

TOPIC_LABEL_MAP = {
    "stablecoin_regulation": "稳定币监管",
    "card_acquiring": "卡收单",
    "cross_border_payment": "跨境支付",
    "virtual_asset": "虚拟资产",
    "aml_compliance": "反洗钱合规",
    "sanctions_compliance": "制裁合规",
    "market_entry": "市场准入",
    "consumer_protection": "消费者保护",
    "data_privacy": "数据隐私",
}

TOPIC_LABELS = {
    "sanctions": "制裁",
    "aml": "反洗钱",
    "cft": "反恐融资",
    "kyc": "KYC要求",
    "market_entry": "市场准入",
    "consumer_protection": "消费者保护",
    "data_privacy": "数据隐私",
    "stablecoin": "稳定币监管",
    "crypto_asset": "加密资产",
    "cross_border": "跨境支付",
    "payment_system": "支付系统",
    "payment_services_licensing": "支付牌照许可",
    "virtual_asset_service_provider": "虚拟资产服务商",
    "card_acquiring": "卡收单业务",
    "stablecoin_regulation": "稳定币监管",
    "cross_border_payment": "跨境支付",
    "aml_compliance": "反洗钱合规",
    "sanctions_compliance": "制裁合规",
    "digital_currency": "数字货币",
    "open_banking": "开放银行",
}


# ─── Emoji visual icon system ──────────────────────────────────────────────
# Used across all Chinese-facing templates for visual hierarchy & rhythm.

CATEGORY_EMOJI = {
    "stablecoin": "💎", "card_acquiring": "💳", "card": "💳",
    "cross_border_payment": "🌐", "crossborder": "🌐",
    "msb": "🏦", "kyb": "🔍", "aml": "🛡️",
    "sanctions": "🚫", "sanctions_compliance": "🚫",
    "virtual_asset": "₿", "crypto_asset": "₿",
    "market_entry": "🚪", "consumer_protection": "👥",
    "data_privacy": "🔒", "aml_compliance": "🛡️",
    "payment_system": "⚡", "enforcement_action": "⚖️",
    "guidance": "📋", "rulemaking": "📜",
    "other": "📌",
}

RISK_EMOJI = {
    "high": "🔴", "medium": "🟡", "low": "🟢",
}

URGENCY_EMOJI = {
    "immediate": "🚨", "short_term": "⏰",
    "medium_term": "📅", "long_term": "🗓️",
    "informational": "ℹ️",
}

SECTION_EMOJI = {
    "overview": "📋", "why_matters": "💡",
    "impact": "🎯", "timeline": "📊",
    "action": "✅", "risk": "⚠️",
    "summary": "📸", "checklist": "🔗",
    "editor_view": "👁️", "reading": "📎",
    "highlight": "🔑",
}


def _category_emoji(topic: str, event_type: str, default="📌") -> str:
    """Get the emoji for a given topic/event type."""
    # Try topic first, then event_type
    for key in (topic, event_type):
        for pattern, emoji in CATEGORY_EMOJI.items():
            if pattern in key:
                return emoji
    return default


def _urgency_emoji(urgency: str) -> str:
    return URGENCY_EMOJI.get(urgency, "ℹ️")


def _risk_emoji(level: str) -> str:
    return RISK_EMOJI.get(level, "⚪")


def _risk_type_emojis(risk_types: list) -> str:
    """Convert risk type list to emoji-prefixed line."""
    RT_EMOJI = {
        "regulatory_penalty": "💰", "licensing_restriction": "🔐",
        "market_access_restriction": "🚪", "operational_risk": "⚙️",
        "reputation_risk": "📢", "aml_risk": "🛡️",
        "sanctions_risk": "🚫", "compliance_cost_increase": "📈",
        "legal_exposure": "⚖️", "financial_loss": "💸",
        "operational_disruption": "🔧", "systemic_risk": "🌍",
    }
    if not risk_types:
        return "暂无具体风险提示"
    return " | ".join(
        f"{RT_EMOJI.get(r, '•')}{_map_enum(r, RISK_TYPE_LABELS, r)}"
        for r in risk_types[:5]
    )


# ─── Template loading ──────────────────────────────────────────────────────

def load_template(name: str) -> str:
    """Load a template file by name (without .md suffix)."""
    path = TEMPLATES_DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Template not found: {path}")
    return path.read_text(encoding="utf-8")


# ─── Context building ──────────────────────────────────────────────────────

def _get_nested(d: dict, path: str, default=""):
    """Get a nested dict value using dot notation path."""
    keys = path.split(".")
    current = d
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key, default)
        else:
            return default
    return current if current is not None else default


def _map_enum(value, mapping: dict, default="") -> str:
    """Map an enum value to its human-readable label."""
    if not value:
        return default
    return mapping.get(value, str(value))


def _map_enum_list(values: list, mapping: dict) -> str:
    """Map a list of enum values to comma-separated labels."""
    if not values:
        return "未指定"
    labels = [_map_enum(v, mapping) for v in values]
    return "、".join(labels)


def _synthesize_missing_field(event: dict, field: str) -> str:
    """Fallback text for V1 events that have empty smart fields."""
    event_type = _get_nested(event, "classification.event_type", "regulatory event")
    source = _get_nested(event, "source.name", "regulatory body")
    jurisdiction = _get_nested(event, "jurisdiction.primary", "")
    affected = event.get("affected_parties", {})
    affected_list = affected.get("directly_affected", [])
    affected_readable = _map_enum_list(affected_list, AFFECTED_PARTY_LABELS)
    action_types = _get_nested(event, "action.action_type", [])
    risk_types = _get_nested(event, "impact.risk_type", [])

    synthetics = {
        "business_impact": (
            f"本次{_map_enum(event_type, EVENT_TYPE_HEADLINES, event_type)}来自{source}"
            f"（{'管辖' + jurisdiction if jurisdiction else ''}），"
            f"影响{affected_readable or '相关行业主体'}。"
            f"建议相关企业评估自身业务是否涉及受监管范围。"
        ),
        "compliance_impact": (
            f"合规团队需关注本次事件涉及的"
            f"{_map_enum_list(action_types, ACTION_TYPE_LABELS) or '合规要求变更'}"
            f"相关领域。"
            f"建议及时更新内部合规政策和流程。"
        ),
        "effective_date": (
            f"参考发布时间: {_get_nested(event, 'meta.published_at', '待确认')}"
        ),
        "deadline": (
            f"请关注监管机构后续公告中的最终截止日期"
        ),
    }
    return synthetics.get(field, "待补充")


# ─── China PSP perspective synthesis ─────────────────────────────────────

def _synthesize_china_psp_impact(event: dict) -> str:
    """Synthesize China cross-border PSP-specific impact analysis."""
    event_type = _get_nested(event, "classification.event_type", "")
    topic = _get_nested(event, "classification.topic", "")
    affected = event.get("affected_parties", {})
    affected_list = affected.get("directly_affected", [])
    china_rel = event.get("impact", {}).get("china_relevance", "low")

    affected_psp = any(a in ("payment_service_provider", "money_services_business",
                             "fintech", "merchant", "card_acquiring_bank")
                       for a in affected_list)
    if not affected_psp and china_rel == "low":
        return "此次事件对中国跨境支付机构暂无直接业务影响，但建议作为行业趋势持续跟踪。"

    if "stablecoin" in topic or "virtual_asset" in topic:
        return (
            "中国跨境支付机构需特别关注以下方面：\n\n"
            "- **储备资产要求的影响**：100%优质资产储备要求意味着持牌机构的资金使用效率将显著降低。"
            "对于同时经营汇款业务的MSO/MSB机构，资金池的拆分管理会增加运营复杂度。\n"
            "- **MSO/MSB业务衔接**：持牌汇款机构需检查现有稳定币合作方是否满足新规的储备证明要求。"
            "如果合作方没有应对方案，可能需要更换合作方或调整产品线。\n"
            "- **合规成本测算**：月度报告义务将增加合规人力投入。"
            "根据类似监管要求的行业经验，合规运营成本可能上升30-50%。"
            "建议在Q3前完成成本测算，评估是否转嫁或吸收。\n"
            "- **牌照策略重新评估**：尚未申请牌照的机构需要评估——"
            "如果合规成本超过预期收益，延期进入可能是更合理的选择。"
            "反之，如果判断监管门槛会随时间进一步提高，早申请反而有先发优势。\n"
            "- **行业格局预判**：新规会加速行业分化——合规能力强的机构获得更多信任和客户，"
            "合规薄弱的机构逐步退出市场。长期看，这有利于行业健康发展。"
        )
    if "card_acquiring" in topic or "card" in event_type or "visa" in str(event).lower():
        return (
            "中国跨境支付机构需特别关注以下方面：\n\n"
            "- **收单业务费率影响**：Visa/Mastercard规则变更直接影响中国收单机构和商户的成本结构。"
            "对中国跨境收款平台来说，费率调整可能意味着利润空间进一步收窄。"
            "大型机构可以通过规模优势消化，中小型机构则需要考虑调整定价策略。\n"
            "- **争议处理流程重构**：退单码结构更新要求收单机构同步调整内部争议处理系统。"
            "这不仅是技术层面的改动，也涉及运营流程的重新设计——"
            "争议处理团队需要重新培训，商户端需要更新操作指南。\n"
            "- **跨境收单通道评估**：涉及美国、欧盟和亚太区的收单业务均需逐一评估。"
            "不同地区的规则生效时间可能存在差异，需要制定差异化的切换计划。"
            "建议优先处理交易量最大的通道。\n"
            "- **商户端传导效应**：收单成本上升可能传导至中国跨境卖家，影响商户留存。"
            "提前准备沟通方案和过渡期安排，可以减少商户流失。"
            "对于高价值商户，可以考虑定制化方案分摊成本压力。\n"
            "- **系统扩展性考量**：考虑到Mastercard通常会在Visa调整后6-12个月跟进，"
            "系统改造时应预留兼容两套卡组织的参数配置能力，避免重复投入。"
        )
    if "sanctions" in topic or "enforcement" in event_type:
        return (
            "中国跨境支付机构需特别关注以下方面：\n\n"
            "- **制裁筛查系统升级**：执法行动涉及的实体名单需立即更新至内部筛查系统。"
            "不要只依赖第三方名单服务商的自动更新，执法公告中的新增实体可能需要手动录入。\n"
            "- **MSB合规审查加码**：汇款机构需系统性地检查交易对手方是否涉及受制裁实体。"
            "这笔存量业务排查的工作量不小，建议分批次进行，优先处理高风险的通道和客户。\n"
            "- **跨境交易监控强化**：涉及敏感辖区的跨境交易需加强实时监控能力。"
            "如果当前的监控规则是基于静态名单，需要考虑升级到支持动态策略的系统架构。\n"
            "- **Travel Rule合规适配**：如果涉及虚拟资产转移，需确认是否触发了Travel Rule申报义务。"
            "不同司法管辖区对Travel Rule的实施进度不一致，需要逐一确认。\n"
            "- **合规冗余设计**：建议建立一个快速响应机制——"
            "当监管机构发布新名单或新指引时，能在24小时内完成内部评估和系统更新。"
            "这个能力的建设需要合规团队和技术团队的协同配合。"
        )
    return (
        "中国跨境支付机构应从以下维度评估影响：\n\n"
        "- **合规策略对齐**：检查内部合规政策与监管新规的差距。"
        "建议合规团队组织一次专题研讨，逐条对照新规要求，识别差距项并制定整改时间表。\n"
        "- **系统适配评估**：判断是否需要调整交易监控、筛查或报告系统。"
        "系统改造通常需要2-3个月的开发和测试周期，建议不要等到截止日期临近再动手。\n"
        "- **合作方尽调更新**：对涉及相关辖区的合作方进行补充尽调。"
        "监管环境变化后，合作方的合规状态可能需要重新评估，"
        "尤其是其牌照有效期、报告义务履行情况等关键信息。\n"
        "- **成本影响测算**：评估合规升级对业务成本和利润的影响。"
        "这直接影响到定价策略和业务规划，建议在制定年度预算时充分考虑合规成本的增长。"
    )


def _synthesize_china_90day_outlook(event: dict) -> str:
    """Synthesize 30-90 day outlook for Chinese PSPs."""
    urgency = _get_nested(event, "classification.urgency", "informational")
    event_type = _get_nested(event, "classification.event_type", "")
    topic = _get_nested(event, "classification.topic", "")
    china_rel = event.get("impact", {}).get("china_relevance", "low")

    items = []

    if urgency == "immediate":
        items.append("**30天内**：立即启动合规差距分析，识别现有流程与新规之间的硬性差距。不要等到细则全出来再动手——框架层面的差距可以先行评估。")
        items.append("**60天内**：完成内部政策修订草稿和系统改造方案。涉及IT系统改动的，建议在60天内完成技术方案评审，预留足够的开发和测试时间。")
        items.append("**90天内**：实施首轮合规培训，确保核心团队对新规有充分理解。同时启动内部试运行，提前暴露流程中的问题。")
    elif urgency == "short_term":
        items.append("**30天内**：审阅现有合规政策，识别需要更新的条款。重点审查与新规直接冲突的部分，优先处理。")
        items.append("**60天内**：完成合规差距评估，制定整改计划和预算。合规升级涉及的成本需要在预算周期前纳入规划。")
        items.append("**90天内**：启动系统改造或流程调整。如果涉及跨部门协作，建议在90天内完成核心改动，预留缓冲期应对意外情况。")
    elif urgency == "medium_term":
        items.append('**30天内**：内部通报相关部门，指定负责人跟踪监管进展。这个阶段最重要的是"有人盯着"——指定专人定期检视政策动态。')
        items.append("**60天内**：完成初步影响评估，确定是否需要调整业务策略。如果有重大影响，建议在60天内形成决策意见供管理层参考。")
        items.append("**90天内**：启动合规准备工作，包括系统评估和流程梳理。中期事项容易拖延，建议设定明确的里程碑和责任人。")
    else:
        items.append("**30天内**：合规团队内部审阅，判断是否影响现有业务。不需要深入分析，但要有一个明确的判断结论。")
        items.append("**90天内**：滚动跟踪监管动态，准备可能的合规调整。当前优先级不高，但不能完全搁置——定期回检是最低要求。")

    if china_rel in ("direct", "indirect"):
        if "stablecoin" in topic:
            items.append("**持续关注**：香港金管局后续实施细则和过渡期安排。细则的发布节奏直接影响合规改造的时间窗口。")
            items.append("**关注点**：新加坡MAS是否跟进类似要求。如果跟进，布局两地的机构需要评估要求差异。")
        if "card_acquiring" in topic:
            items.append("**持续关注**：卡组织规则更新对中国收单机构的实际影响，以及同行的应对策略——这往往是判断自己节奏的重要参考。")
        items.append("**关注点**：其他司法管辖区是否跟进类似监管要求。一个监管机构的动作往往是全球趋势的起点。")

    return "\n\n".join(items)


def _synthesize_china_observable_actions(event: dict) -> str:
    """Synthesize specific observable action items for Chinese PSPs."""
    action_types = _get_nested(event, "action.action_type", [])
    event_type = _get_nested(event, "classification.event_type", "")
    topic = _get_nested(event, "classification.topic", "")

    specific_actions = []

    if "stablecoin" in topic or "virtual_asset" in topic:
        specific_actions.append("检查银行尽调问卷是否新增稳定币储备、制裁筛查、Travel Rule相关问题——银行端的要求变化往往先于监管细则落地")
        specific_actions.append("评估月度报告要求对合规团队人力的影响，考虑自动化报告工具——手动完成月度报告的成本可能被严重低估")
        specific_actions.append("与现有稳定币合作方确认其合规状态和储备证明——合作方的合规能力直接影响自身的牌照申请进度")
        specific_actions.append("制定牌照申请或放弃的时间决策框架——明确在什么条件下申请、什么条件下暂缓，避免被动决策")
    if "card_acquiring" in topic:
        specific_actions.append("核对收单行合同中的退单处理条款，确保与Visa/Mastercard新规则一致——合同条款的更新往往需要1-2个月的法务审核周期")
        specific_actions.append("确认内部争议处理系统能处理新的退单原因码——建议在开发前先确认是否需要同时兼容旧码，避免过渡期出现处理断裂")
        specific_actions.append("评估费率调整对商户定价的影响，提前准备商户沟通方案——商户端的反应速度比内部预期的要快，需要前置沟通")
        specific_actions.append("关注Mastercard是否跟进类似规则变更——如果跟进，系统改造计划需要预留扩展性，避免重复投入")
    if "sanctions" in topic or "screening" in str(event).lower():
        specific_actions.append("立即更新内部制裁筛查名单——不要只依赖第三方服务的自动推送，执法公告中的新增实体可能更快出消息")
        specific_actions.append("检查是否有存量交易涉及新增制裁实体——这笔排查工作量大，建议分批次优先处理高价值和高风险交易")
        specific_actions.append("对相关业务线进行制裁合规培训——名单更新后，一线业务人员需要知道如何处理触发筛查的交易")
    if not specific_actions:
        specific_actions.append("合规团队组织专题讨论，评估事件对现有业务的具体影响——建议形成书面评估报告，作为后续决策的依据")
        specific_actions.append("关注监管机构后续发布的实施指引和常见问题解答——细节往往在FAQ里，不要只看正文")
        specific_actions.append("收集同行应对策略，判断是否需要调整自身合规节奏——同行的动作可以帮你判断自己的节奏是否合理")

    return "\n".join(f"- {a}" for a in specific_actions)


def _synthesize_editor_observation(event: dict) -> str:
    """Synthesize an editor's personal observation/opinion on the event."""
    event_type = _get_nested(event, "classification.event_type", "")
    topic = _get_nested(event, "classification.topic", "")
    source_name = _get_nested(event, "source.name", "监管机构")
    urgency = _get_nested(event, "classification.urgency", "informational")
    china_rel = event.get("impact", {}).get("china_relevance", "low")
    action_required = _get_nested(event, "action.action_required", False)

    if "stablecoin" in topic or "virtual_asset" in topic:
        return (
            f"{source_name}此次更新释放了一个明确的信号：稳定币监管正在从框架讨论进入实操落地阶段。"
            "100%储备资产要求本身在预期之内，真正值得关注的是月度报告义务的操作细节——"
            "报告口径如何界定、审计标准是什么、跨境场景下如何落地，这些细则将直接决定合规成本的高低。\n\n"
            "从国际对比来看，香港此次的监管框架在储备资产范围和报告频率上比新加坡的PSO框架更为严格，"
            "意味着在香港申请牌照的机构面临更高的合规门槛。"
            "对于同时布局香港和新加坡市场的机构，需要区分两套监管要求，合规团队的配置压力会更大。\n\n"
            "我们判断，2026年下半年将看到更多司法管辖区跟进类似要求。"
            "当前有香港MSO/MSB牌照的机构，建议在Q3前完成内部合规差距评估，"
            "为可能的牌照申请窗口期做好准备。"
        )
    if "card_acquiring" in topic or "card" in event_type:
        operator_good = "有价值的" if china_rel != "low" else "行业参考性的"
        impact_note = (
            "对中国收单机构和跨境卖家来说，费率调整和退单规则变更的影响需要分开评估。"
            if china_rel != "low"
            else "虽然对中国市场直接影响有限，但反映了卡组织规则持续收紧的趋势。"
        )
        return (
            f"{source_name}此次规则更新是一则{operator_good}行业信号。"
            f"{impact_note}"
            "退单规则变更通常有3-6个月的过渡期，系统层面的调整时间相对充裕。"
            "但费率调整往往生效更快，对利润空间的挤压立竿见影——"
            "这对利润率本就不高的中国跨境收款机构来说，意味着需要重新评估定价模型。\n\n"
            "一个值得注意的趋势：Mastercard通常会在Visa调整后6-12个月内跟进类似变更。"
            "收单机构如果现在只针对Visa的变更做系统改造，半年后可能又需要再改一次。"
            "建议在系统设计时预留扩展性，一次性兼容两套卡组织的规则变化。"
        )
    if "enforcement" in event_type:
        return (
            f"{source_name}此次执法行动表明监管机构在持续加大合规执行力度。"
            "从过往案例看，这类执法行动往往不是孤立的——"
            "一个监管机构的处罚，通常会引发其他司法管辖区对同类机构的关注。"
            "对于跨境支付机构而言，尤其是在多个市场展业的机构，"
            "需要将这个案例视为全集团合规检查的触发信号。\n\n"
            "具体来说，合规团队应该从三个维度对照自查："
            "第一，业务条线是否涉及被处罚的同类产品或服务；"
            "第二，现有的KYC/CDD流程是否能经得起同等力度的检查；"
            "第三，交易监控系统的覆盖率是否足够，有没有盲区。"
            "这不仅是风险管理，也直接关系到牌照的持续有效性。"
        )
    return (
        f"此次来自{source_name}的动态反映了全球监管环境持续趋严的大趋势。"
        "跨境支付机构不应将其视为孤立事件，而应放在全球合规升级的背景下理解。\n\n"
        "一个关键的判断依据是事件之间的关联性——"
        "当多个监管机构在同一时间段对同一类业务提出更严格的要求时，"
        "这通常意味着行业性的合规标准在系统性提升。"
        "在这种情况下，被动应对的机构会越来越吃力，"
        "主动将合规能力转化为竞争壁垒的机构，反而能获得更大的市场空间。\n\n"
        "提前布局合规能力，不仅是风险管理的需要，也是建立长期竞争优势的选择。"
    )


def _synthesize_china_moments_insight(event: dict) -> str:
    """Synthesize a natural, WeChat-moments-style insight (all Chinese, 200-300 chars)."""
    source_name = _get_nested(event, "source.name", "监管机构")
    event_type = _get_nested(event, "classification.event_type", "")
    topic = _get_nested(event, "classification.topic", "")
    urgency = _get_nested(event, "classification.urgency", "informational")
    china_rel = event.get("impact", {}).get("china_relevance", "low")
    affected = event.get("affected_parties", {})
    affected_list = affected.get("directly_affected", [])

    # Use mapped labels
    affected_mapped = _map_enum_list(affected_list, AFFECTED_PARTY_LABELS)
    event_type_label = _map_enum(event_type, EVENT_TYPE_HEADLINES, event_type)
    topic_label = _map_enum(topic, TOPIC_LABELS, topic)

    urgency_map = {
        "immediate": "事情比较急，建议尽快关注",
        "short_term": "短期值得关注一下",
        "medium_term": "中长期趋势，先了解起来",
        "informational": "了解一下即可",
    }
    urgency_note = urgency_map.get(urgency, "值得关注")

    if "stablecoin" in topic:
        base = (
            f"刚看到{source_name}更新了稳定币储备要求。"
            f"100%优质资产储备、月度报告义务——这个{urgency_note}。"
        )
        if china_rel != "low":
            base += (
                "有HK营业执照的机构建议认真评估合规成本，特别是月度报告怎么落地。"
                "从国际对比看，香港这次比新加坡更严，同时布局两地的机构要注意区分要求。"
            )
        else:
            base += (
                "香港这个节奏，估计后面新加坡、阿联酋也会跟进类似的规则。"
                "有在香港做业务的同行，建议现在就开始评估影响，别等细则出来再动手。"
            )
        return base

    if "card_acquiring" in topic or "card" in event_type or "visa" in str(event).lower():
        base = (
            f"{source_name}更新了{event_type_label}相关规则。"
            f"涉及{affected_mapped}，{urgency_note}。"
        )
        if china_rel != "low":
            base += (
                "建议尽快核对一下收单行的合同条款和退单处理流程，"
                "看看新规则怎么对接。如果你们在做跨境收单，"
                "费率调整和退单码变更可能直接影响商户端的定价和运营流程。\n\n"
                "一个值得留意的点：Mastercard通常会在Visa调整后6-12个月内跟进类似变更。"
                "系统改造时建议预留扩展性，一次性兼容两套卡组织的规则。"
            )
        else:
            base += (
                "做国际收单业务的同行建议关注一下细则变化，"
                "特别是退单处理流程和费率调整对商户的影响。"
                "系统改造的成本不低，一次性做对比改两次划算。"
            )
        return base

    if "enforcement" in event_type:
        return (
            f"{source_name}出了一个新执法案例。涉及{affected_mapped}，{urgency_note}。"
            "合规团队可以对照检查一下自己的筛查流程，"
            "看看有没有类似的风险点。这种案子通常不是孤立的——"
            "一个监管机构的处罚，往往会引发其他司法管辖区对同类机构的关注。"
        )

    if "sanctions" in topic:
        return (
            f"{source_name}在{topic_label}方面有了新动向。"
            f"涉及{affected_mapped}，{urgency_note}。"
            "建议合规团队立即更新筛查名单，检查是否有存量交易受到影响。"
        )

    # Generic — ensure we always use mapped labels
    action_required = _get_nested(event, "action.action_required", False)
    action_note = "这次明确要求机构采取行动，不是看看就完事的。" if action_required else "虽然不强制要求立即动作，但值得提前了解起来。"
    china_note = "虽然跟中国跨境支付没有直接关系，但全球趋势总会传到的。" if china_rel == "low" else "这个对中国业务有直接影响，建议认真看看影响范围。"
    return (
        f"来自{source_name}的最新{event_type_label}动态，"
        f"涉及{topic_label}相关领域，{affected_mapped or '影响行业各方'}。"
        f"\n\n{urgency_note}。{action_note}\n\n{china_note}\n\n"
        f"读了几遍原文，有几个点值得特别留意：细则的执行时间表、"
        f"对现有合规流程的具体影响、以及同行们的应对策略。"
        f"跨境支付合规这块确实越来越细致了，建议有空翻翻原文。"
    )


def _build_context(event: dict) -> dict:
    """Build a flat dict of all template placeholders from the event."""
    meta = event.get("meta", {})
    source = event.get("source", {})
    jurisdiction = event.get("jurisdiction", {})
    classification = event.get("classification", {})
    impact = event.get("impact", {})
    action = event.get("action", {})
    affected = event.get("affected_parties", {})
    entities = event.get("entities", [])

    event_type = classification.get("event_type", "")
    topic = classification.get("topic", "")
    urgency = classification.get("urgency", "informational")
    confidence_str = classification.get("confidence", "draft")

    confidence_score = {"confirmed": "高", "draft": "中", "proposal": "低", "rumor": "极低"}.get(
        confidence_str, "中"
    )

    # Title — clean up "Title: " prefix and truncate long titles
    title_cn = meta.get("title_cn", "")
    title_en = meta.get("title_en", "")
    if title_en and title_en.startswith("Title:"):
        title_en = title_en[len("Title:"):].strip()
        # Remove newlines within title
        title_en = title_en.split("\n")[0].strip()
        if title_en.endswith("..."):
            title_en = title_en[:-3]  # strip leading "..." if it's a continuation
    # Truncate long English titles for headline
    if title_en and len(title_en) > 60:
        title_en = title_en[:57] + "..."
    headline = title_cn or title_en or "未命名事件"

    # Affected parties
    affected_list = affected.get("directly_affected", [])
    affected_readable = _map_enum_list(affected_list, AFFECTED_PARTY_LABELS)
    affected_products = _map_enum_list(affected.get("products", []), PRODUCT_LABELS)
    affected_channels = _map_enum_list(affected.get("channels", []), CHANNEL_LABELS)

    # What happened synthesis
    event_type_label = _map_enum(event_type, EVENT_TYPE_HEADLINES, event_type)
    topic_label = _map_enum(topic, TOPIC_LABELS, topic)
    source_name = source.get("name", "未知")
    jur_label = COUNTRY_LABELS.get(jurisdiction.get("primary", ""), jurisdiction.get("primary", ""))
    what_happened = (
        f"{source_name}（{jur_label}）发布了一项关于{topic_label}的{event_type_label}。"
    )

    # Business impact
    biz_impact = impact.get("business_impact", "")
    if not biz_impact:
        biz_impact = _synthesize_missing_field(event, "business_impact")

    # Compliance impact
    comp_impact = impact.get("compliance_impact", "")
    if not comp_impact:
        comp_impact = _synthesize_missing_field(event, "compliance_impact")

    # China relevance
    china_rel = impact.get("china_relevance", "none")
    china_detail = impact.get("china_relevance_detail", "")
    china_labels = {"direct": "直接影响", "indirect": "间接影响", "low": "影响有限", "none": "无直接影响"}
    china_rel_label = china_labels.get(china_rel, china_rel)
    if not china_detail:
        if china_rel == "direct":
            china_detail = "该事件对中国支付行业有直接影响，建议密切跟踪。"
        elif china_rel == "indirect":
            china_detail = "该事件可能间接影响中国支付行业的海外业务或跨境支付活动。"
        elif china_rel == "low":
            china_detail = "该事件对中国支付行业影响有限，但仍需保持关注。"
        else:
            china_detail = "该事件与中国支付行业无直接关联。"

    # Why it matters
    urgency_label = URGENCY_LABELS.get(urgency, "参考信息")
    risk_types = impact.get("risk_type", [])
    risk_labels = _map_enum_list(risk_types, RISK_TYPE_LABELS)

    why_it_matters = (
        f"此事件被标记为「{urgency_label}」，涉及{risk_labels or '合规风险'}。"
    )

    # Actions
    action_types = action.get("action_type", [])
    action_labels = [_map_enum(at, ACTION_TYPE_LABELS) for at in action_types if at]
    action_labels = [a for a in action_labels if a]

    action_owner = action.get("action_owner", "")
    owner_map = {
        "compliance_officer": "合规官",
        "management": "管理层",
        "legal_counsel": "法律顾问",
        "board": "董事会",
        "all_staff": "全体员工",
    }
    owner_label = owner_map.get(action_owner, action_owner)

    actions_items = []
    for al in action_labels:
        owner_str = f"（{owner_label}）" if owner_label else ""
        actions_items.append(f"- {al}{owner_str}")
    actions = "\n".join(actions_items) if actions_items else "暂无具体行动建议"
    actions_short = "、".join(action_labels[:3]) if action_labels else "待确认"

    # Deadline
    effective_date = action.get("effective_date", "")
    deadline = action.get("deadline", "")
    deadline_parts = []
    if effective_date:
        deadline_parts.append(f"生效日期: {effective_date}")
    if deadline:
        deadline_parts.append(f"截止日期: {deadline}")
    deadline_text = " | ".join(deadline_parts) if deadline_parts else ""
    if not deadline_text:
        deadline_text = f"生效日期: {_get_nested(event, 'meta.published_at', '待确认')}"

    # Monitoring points
    monitoring_items = _derive_monitoring_points(event)
    monitoring_lines = [
        f"- {m['point']}（{m['reason']}）" for m in monitoring_items
    ]
    monitoring = "\n".join(monitoring_lines) if monitoring_lines else "暂无特定关注点。"

    # Weekly bullets
    bullets = [
        f"- **事件**: {source_name}发布{topic_label}相关{event_type_label}",
        f"- **紧迫程度**: {urgency_label}",
        f"- **受影响方**: {affected_readable or '待确认'}",
        f"- **业务影响**: {biz_impact[:100]}{'...' if len(biz_impact) > 100 else ''}",
        f"- **合规影响**: {comp_impact[:100]}{'...' if len(comp_impact) > 100 else ''}",
    ]
    if china_detail:
        bullets.append(f"- **中国相关性**: {china_rel_label} — {china_detail[:80]}{'...' if len(china_detail) > 80 else ''}")

    # China outlook for wechat
    china_outlook = ""
    china_outlook_section = ""
    if china_rel in ("direct", "indirect"):
        china_outlook = (
            f"\n\n**对中国市场的启示**\n\n"
            f"{china_detail}\n\n"
            f"中国支付行业出海企业需密切关注该监管动态的后续发展。"
        )
        china_outlook_section = (
            f"中国支付行业出海企业需密切关注该监管动态的后续发展。"
            f"建议合规团队评估现有跨境支付业务是否涉及相关监管范围，"
            f"必要时调整合规策略和业务流程。"
        )
    elif china_rel == "low":
        china_outlook_section = (
            f"虽然此次事件对中国支付行业直接影响有限，"
            f"但行业趋势表明跨境支付监管环境持续趋严，"
            f"建议保持关注以备未来合规准备。"
        )
    else:
        china_outlook_section = (
            f"此次事件与中国支付行业无直接关联，"
            f"但可作为行业监管趋势的参考。"
        )

    # Published_at
    published_at = meta.get("published_at", "")

    # Executive summary
    exec_summary = f"{source_name}发布了一项{topic_label}相关的{event_type_label}。{biz_impact[:60]}"

    # Generate ID
    now = datetime.datetime.now()
    int_id = f"INT-{now.strftime('%Y%m%d')}-{hash(str(event)) % 10000:04d}"

    # ── China PSP perspective synthesis ──────────────────────────────────
    china_psp_impact = _synthesize_china_psp_impact(event)
    china_psp_90day = _synthesize_china_90day_outlook(event)
    china_psp_actions = _synthesize_china_observable_actions(event)
    editor_obs = _synthesize_editor_observation(event)
    china_moments = _synthesize_china_moments_insight(event)

    # ── New synthesis for upgraded template ──────────────────────────────
    # Opening: first sentence of editor_observation as the "一句话结论"
    opening = editor_obs.split("。")[0] + "。"

    # Discussion question
    discussion_questions = {
        "stablecoin": "你所在的机构有涉及稳定币业务吗？新政对你们的合规成本影响大吗？",
        "card": "最近卡组织的规则变更，你们合规团队有在跟进吗？实际操作中遇到什么问题了？",
        "crossborder": "跨境支付监管持续收紧，你们在实际操作中遇到的最大挑战是什么？",
        "aml": "反洗钱合规要求越来越高，你们团队在系统升级方面有什么经验可以分享？",
        "sanctions": "制裁合规这块，你们的筛查系统能覆盖最新的名单变化吗？",
        "enforcement": "监管执法力度在加大，你们最近在合规方面做了哪些调整？",
    }
    dq_key = None
    for k in discussion_questions:
        if k in topic or k in event_type:
            dq_key = k
            break
        if k in str(event).lower():
            dq_key = k
    discussion_question = discussion_questions.get(dq_key,
        "这个监管动态对你们业务有影响吗？在实际操作中遇到什么情况了？欢迎聊聊。")

    timeline_derived = _derive_timeline(event)

    context = {
        "headline": headline,
        "headline_en": title_en or headline,
        "executive_summary": exec_summary,
        "what_happened": what_happened,
        "why_it_matters": why_it_matters,
        "business_impact": biz_impact,
        "compliance_impact": comp_impact,
        "china_relevance": china_rel_label,
        "china_relevance_detail": china_detail,
        "china_psp_impact_detail": china_psp_impact,
        "china_psp_90day_outlook": china_psp_90day,
        "china_psp_observable_actions": china_psp_actions,
        "editor_observation": editor_obs,
        "china_moments_insight": china_moments,
        "who_affected": affected_readable,
        "affected_products": affected_products,
        "affected_channels": affected_channels,
        "actions": actions,
        "actions_short": actions_short,
        "deadline": deadline,
        "deadline_text": deadline_text,
        "effective_date": effective_date,
        "source_name": source_name,
        "source_type": source.get("source_type", ""),
        "jurisdiction": jur_label,
        "published_at": published_at,
        "generated_at": now.strftime("%Y-%m-%d %H:%M"),
        "confidence": confidence_score,
        "urgency": urgency,
        "urgency_label": urgency_label,
        "intelligence_id": int_id,
        "event_type": event_type_label,
        "topic": topic_label,
        "monitoring": monitoring,
        "weekly_bullets": "\n".join(bullets),
        "china_outlook": china_outlook,
        "china_outlook_section": china_outlook_section,
        "risk_types": risk_labels,
        # ── New fields for Content Framework v2 ──
        "opening": opening,
        "discussion_question": discussion_question,
        "timeline_30_60_90": timeline_derived,
    }
    return context


# ─── Monitoring point derivation ───────────────────────────────────────────

# ─── New synthesis functions for upgraded WeChat template ─────────────────

def _synthesize_main_editor_take(event: dict) -> str:
    """Synthesize a first-person '主理人' take on the event, more conversational."""
    source_name = _get_nested(event, "source.name", "监管机构")
    event_type = _get_nested(event, "classification.event_type", "")
    topic = _get_nested(event, "classification.topic", "")
    urgency = _get_nested(event, "classification.urgency", "informational")
    china_rel = event.get("impact", {}).get("china_relevance", "low")
    affected = event.get("affected_parties", {})
    affected_list = affected.get("directly_affected", [])

    topic_label = _map_enum(topic, TOPIC_LABELS, topic)
    event_label = _map_enum(event_type, EVENT_TYPE_HEADLINES, event_type)

    urgency_notes = {
        "immediate": "信号很明确——监管机构正在加速推进，留给行业准备的时间窗口越来越窄了。",
        "short_term": "虽然不要求立刻行动，但节奏感很重要——建议在下次合规委员会前完成初步评估。",
        "medium_term": "中期趋势已经形成，建议先把框架搭起来，细则落地时就不会手忙脚乱。",
        "informational": "目前还处在信息收集阶段，但这种方向性的信号往往是政策落地的前奏。",
    }
    urgency_note = urgency_notes.get(urgency, "值得持续关注后续发展。")

    china_notes = {
        "direct": "尤其是有香港MSO/MSB牌照的机构，这次的影响面可能会比想象中更大。",
        "indirect": "虽然不直接针对中国市场，但做跨境业务的同行很快会感受到传导效应。",
        "low": "短期看对中国市场的直接影响有限，但这类监管动作往往是全球趋势的缩影。",
    }
    china_note = china_notes.get(china_rel, "")

    return (
        f"最近{source_name}在{topic_label}领域出了个{event_label}，"
        f"涉及{_map_enum_list(affected_list, AFFECTED_PARTY_LABELS) or '行业各方'}。"
        f"我的判断是这样：\n\n"
        f"{urgency_note}\n\n"
        f"{china_note}\n\n"
        f"建议合规团队这两天找个时间过一遍，看看和自家业务有没有交集。"
        f"别等到细则全出来才动手——先评估，再决策，节奏要踩准。"
    )


def _derive_compliance_checklist(event: dict) -> str:
    """Derive a compliance checklist table from event data."""
    action_types = _get_nested(event, "action.action_type", [])
    topic = _get_nested(event, "classification.topic", "")
    event_type = _get_nested(event, "classification.event_type", "")

    if action_types:
        checklist = []
        for at in action_types[:6]:
            label = _map_enum(at, ACTION_TYPE_LABELS, at)
            checklist.append(f"| □ {label} | 待评估 | {_risk_emoji('high')}高 | — |")
        if not checklist:
            return ""
        header = "| 检查项 | 状态 | 优先级 | 截止日期 |\n|--------|------|--------|----------|"
        return header + "\n" + "\n".join(checklist)

    # Fallback: derive from topic
    default_items = {
        "stablecoin": [
            "| □ 检查银行尽调问卷是否新增稳定币相关问题 | 待评估 | 🔴高 | — |",
            "| □ 评估月度报告要求对合规团队人力的影响 | 待评估 | 🟡中 | — |",
            "| □ 与稳定币合作方确认其合规状态 | 待评估 | 🟡中 | — |",
        ],
        "card_acquiring": [
            "| □ 核对收单行合同中的退单处理条款 | 待评估 | 🔴高 | — |",
            "| □ 确认内部争议处理系统能处理新退单码 | 待评估 | 🔴高 | — |",
            "| □ 评估费率调整对商户定价的影响 | 待评估 | 🟡中 | — |",
        ],
        "sanctions": [
            "| □ 更新内部制裁筛查名单 | 待评估 | 🔴高 | — |",
            "| □ 检查存量交易是否涉及新增制裁实体 | 待评估 | 🔴高 | — |",
            "| □ 对相关业务线进行制裁合规培训 | 待评估 | 🟡中 | — |",
        ],
    }
    for key, items in default_items.items():
        if key in topic or key in event_type:
            header = "| 检查项 | 状态 | 优先级 | 截止日期 |\n|--------|------|--------|----------|"
            return header + "\n" + "\n".join(items)

    return ""


def _derive_timeline(event: dict) -> str:
    """Derive a 30-60-90 day timeline with emoji progress bar."""
    urgency = _get_nested(event, "classification.urgency", "informational")
    effective_date = _get_nested(event, "action.effective_date", "")
    deadline = _get_nested(event, "action.deadline", "")

    items = []
    urgency_templates = {
        "immediate": [
            ("30天内", "████████░░ 80%", "启动合规差距分析，评估现有流程与新规的差距"),
            ("60天内", "██████░░░░ 60%", "完成内部政策修订和系统改造方案"),
            ("90天内", "████░░░░░░ 40%", "实施合规培训，确保团队对新规充分理解"),
        ],
        "short_term": [
            ("30天内", "██████░░░░ 60%", "审阅现有合规政策，识别需更新条款"),
            ("60天内", "████████░░ 80%", "完成合规差距评估，制定整改计划"),
            ("90天内", "██████████ 100%", "开始系统改造或流程调整"),
        ],
        "medium_term": [
            ("30天内", "████░░░░░░ 40%", "内部通报相关部门，指定负责人跟踪进展"),
            ("60天内", "██████░░░░ 60%", "完成影响评估，确定是否需要调整业务策略"),
            ("90天内", "████████░░ 80%", "启动合规准备工作"),
        ],
    }
    default_items = [
        ("30天内", "███░░░░░░░ 30%", "合规团队内部审阅，判断是否影响现有业务"),
        ("90天内", "██████░░░░ 60%", "滚动跟踪监管动态，准备可能的合规调整"),
    ]

    template = urgency_templates.get(urgency, default_items)
    for period, progress, action in template:
        line = f"**{period}** `{progress}` {action}"
        items.append(line)

    if effective_date:
        items.append(f"\n> 📅 **生效日期**: {effective_date}")
    if deadline:
        items.append(f"> ⏰ **截止日期**: {deadline}")

    return "\n\n".join(items)


def _derive_keywords(event: dict) -> str:
    """Derive 5-8 keyword tags from event data."""
    keywords = set()
    topic = _get_nested(event, "classification.topic", "")
    event_type = _get_nested(event, "classification.event_type", "")
    jurisdiction = _get_nested(event, "jurisdiction.primary", "")
    source_name = _get_nested(event, "source.name", "")
    risk_types = event.get("impact", {}).get("risk_type", [])
    affected = event.get("affected_parties", {}).get("directly_affected", [])

    topic_label = _map_enum(topic, TOPIC_LABELS, "")
    event_label = _map_enum(event_type, EVENT_TYPE_HEADLINES, "")
    jur_label = COUNTRY_LABELS.get(jurisdiction, jurisdiction)

    if topic_label:
        keywords.add(topic_label)
    if event_label:
        keywords.add(event_label)
    if jur_label:
        keywords.add(jur_label)
    if source_name:
        keywords.add(source_name)

    for rt in risk_types[:3]:
        label = _map_enum(rt, RISK_TYPE_LABELS, "")
        if label:
            keywords.add(label)

    for a in affected:
        label = _map_enum(a, AFFECTED_PARTY_LABELS, "")
        if label:
            keywords.add(label)

    # Add cross-border payment context keywords
    if any(k in topic or "" for k in ["cross_border", "payment", "remittance"]):
        keywords.add("跨境支付")
    if "sanctions" in topic:
        keywords.add("制裁合规")

    return " · ".join(list(keywords)[:8])


def _derive_one_liner(event: dict) -> str:
    """Derive one sentence summary for the one-screen snapshot card."""
    source_name = _get_nested(event, "source.name", "监管机构")
    event_type = _get_nested(event, "classification.event_type", "")
    topic = _get_nested(event, "classification.topic", "")
    china_rel = event.get("impact", {}).get("china_relevance", "low")
    biz_impact = event.get("impact", {}).get("business_impact", "")

    if biz_impact and len(biz_impact) > 15:
        return biz_impact[:120] + ("…" if len(biz_impact) > 120 else "")

    topic_label = _map_enum(topic, TOPIC_LABELS, topic)
    event_label = _map_enum(event_type, EVENT_TYPE_HEADLINES, event_type)
    china_note = {
        "direct": "对中国跨境支付业务有直接影响",
        "indirect": "可能间接影响中国出海支付业务",
        "low": "短期影响有限，但值得关注趋势",
    }.get(china_rel, "")

    return f"{source_name}发布{topic_label}相关{event_label}，{china_note}。"


def _derive_monitoring_points(event: dict) -> list:
    """Derive monitoring points from event classification and fields."""
    points = []
    event_type = _get_nested(event, "classification.event_type", "")
    topic = _get_nested(event, "classification.topic", "")
    urgency = _get_nested(event, "classification.urgency", "informational")
    jurisdiction = _get_nested(event, "jurisdiction.primary", "")

    if event_type == "rulemaking" or event_type == "consultation":
        points.append({
            "point": "最终规则发布",
            "reason": "本次为征求意见/草案，最终版本可能有重要修改"
        })
        points.append({
            "point": "行业反馈分析",
            "reason": "公众意见可能影响最终规则范围和执行时间表"
        })

    if event_type == "enforcement_action":
        points.append({
            "point": "类似执法行动",
            "reason": "监管机构可能对其他同类型机构发起类似执法"
        })
        points.append({
            "point": "行业连锁反应",
            "reason": "被制裁/处罚实体可能触发合作伙伴的合规审查"
        })

    if event_type == "guidance" or event_type == "supervisory_statement":
        points.append({
            "point": "监管检查重点",
            "reason": "指引内容可能成为下次监管检查的评估标准"
        })

    if topic == "stablecoin" or topic == "crypto_asset":
        points.append({
            "point": "其他司法管辖区反应",
            "reason": "各国对加密资产的监管立场可能在年内进一步明确"
        })

    if topic == "sanctions":
        points.append({
            "point": "制裁名单更新",
            "reason": "相关制裁名单可能持续更新，需要定期筛查"
        })

    if topic == "cross_border":
        points.append({
            "point": "跨境支付合规要求变化",
            "reason": "跨境支付监管环境持续趋严"
        })

    if urgency == "immediate":
        points.append({
            "point": "短期实施准备",
            "reason": "紧迫度高，建议立即启动合规差距分析"
        })

    # Generic points
    points.append({
        "point": "其他监管机构跟进",
        "reason": f"{_get_nested(event, 'source.name', '监管')}的行动可能被其他司法管辖区参考"
    })

    return points


# ─── Template filling ──────────────────────────────────────────────────────

def fill_template(template_name: str, context: dict) -> str:
    """Fill a template with context values. Missing keys produce a warning marker."""
    try:
        template = load_template(template_name)
    except FileNotFoundError:
        return f"ERROR: Template '{template_name}' not found."

    # Use string.format with safety for missing keys
    result = template
    for key, value in context.items():
        placeholder = "{" + key + "}"
        if placeholder in result:
            result = result.replace(placeholder, str(value))

    return result


def _count_chinese_chars(text: str) -> int:
    """Count Chinese characters and English words for 'word count'."""
    chinese = len(re.findall(r'[\u4e00-\u9fff]', text))
    english_words = len(re.findall(r'[a-zA-Z]+', text))
    return chinese + english_words


# ─── Intelligence generation ──────────────────────────────────────────────

def generate_intelligence(event: dict, formats: str = "all") -> dict:
    """Generate intelligence JSON from a knowledge event.

    Args:
        event: Knowledge event dict (risk_event_v1 schema)
        formats: "all" or list of format names

    Returns:
        Intelligence event dict (intelligence_v1 schema)
    """
    context = _build_context(event)
    now = datetime.datetime.now()

    intelligence = {
        "meta": {
            "intelligence_id": context["intelligence_id"],
            "format": "unified",
            "generated_at": now.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
            "confidence": 0.85 if context["confidence"] == "高" else 0.6,
        },
        "headline": context["headline"],
        "headline_en": context["headline_en"],
        "executive_summary": context["executive_summary"],
        "why_it_matters": context["why_it_matters"],
        "affected_parties": {
            "summary": context["who_affected"],
            "products": [
                p.strip() for p in context["affected_products"].split("、") if p.strip()
            ],
            "channels": [
                c.strip() for c in context["affected_channels"].split("、") if c.strip()
            ],
        },
        "impact": {
            "business_impact": context["business_impact"],
            "compliance_impact": context["compliance_impact"],
            "china_relevance": context["china_relevance"],
            "china_relevance_detail": context["china_relevance_detail"],
        },
        "recommended_actions": [
            {
                "action": context["actions"],
                "owner": context["actions_short"],
                "deadline": context["deadline"],
            }
        ],
        "monitoring_points": _derive_monitoring_points(event),
        "source_event_ids": [event.get("meta", {}).get("event_id", "")],
        "source": {
            "name": context["source_name"],
            "type": context["source_type"],
            "jurisdiction": context["jurisdiction"],
        },
        "format_outputs": {},
    }

    # Determine which formats to generate
    if formats == "all":
        format_names = ["analyst_note", "executive_brief", "weekly_insight", "wechat_draft", "moments"]
    elif isinstance(formats, str):
        format_names = [formats]
    else:
        format_names = formats

    for fmt in format_names:
        markdown = fill_template(fmt, context)
        word_count = _count_chinese_chars(markdown)
        intelligence["format_outputs"][fmt] = {
            "markdown": markdown,
            "word_count": word_count,
        }

    return intelligence


def export_format(intelligence: dict, format_name: str) -> str:
    """Export a single format markdown from intelligence JSON."""
    fmt = intelligence.get("format_outputs", {}).get(format_name, {})
    if isinstance(fmt, dict):
        return fmt.get("markdown", f"ERROR: Format '{format_name}' not found in intelligence output.")
    return str(fmt)


# ─── File I/O ──────────────────────────────────────────────────────────────

def load_event(path: str) -> dict:
    """Load a knowledge event JSON file."""
    p = Path(path)
    if not p.exists():
        # Try relative to events dir
        p2 = SITE_DIR / "knowledge" / "events" / path
        if p2.exists():
            p = p2
        else:
            raise FileNotFoundError(f"Event file not found: {path}")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def save_intelligence(intelligence: dict, output_dir: Path, prefix: str = ""):
    """Save intelligence JSON and individual format markdowns."""
    output_dir.mkdir(parents=True, exist_ok=True)
    int_id = intelligence["meta"]["intelligence_id"]
    source_slug = intelligence["source"]["name"].lower().replace(" ", "_")

    if not prefix:
        prefix = source_slug

    # Save full intelligence JSON
    json_path = output_dir / f"{prefix}_intelligence.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(intelligence, f, ensure_ascii=False, indent=2)
    print(f"  Intelligence JSON → {json_path}")

    # Save individual format markdowns
    format_labels = {
        "analyst_note": "分析师简报",
        "executive_brief": "行政摘要",
        "weekly_insight": "周报洞察",
        "wechat_draft": "公众号草稿",
        "moments": "朋友圈文案",
    }
    saved = []
    for fmt_name, fmt_label in format_labels.items():
        if fmt_name in intelligence.get("format_outputs", {}):
            markdown = export_format(intelligence, fmt_name)
            md_path = output_dir / f"{prefix}_{fmt_name}.md"
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(markdown)
            wc = intelligence["format_outputs"][fmt_name].get("word_count", 0)
            print(f"  {fmt_label} ({wc}字) → {md_path}")
            saved.append(md_path)

    return json_path, saved


# ─── CLI ───────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Generate intelligence briefs from knowledge events",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--event", "-e", type=str, required=True,
                        help="Path to knowledge event JSON (or filename in knowledge/events/)")
    parser.add_argument("--format", "-f", type=str, default="all",
                        choices=["all", "analyst_note", "executive_brief", "weekly_insight", "wechat_draft", "moments"],
                        help="Output format (default: all)")
    parser.add_argument("--all", dest="gen_all", action="store_true",
                        help="Generate all formats (alias for --format all)")
    parser.add_argument("--output-dir", "-o", type=str, default=None,
                        help="Output directory (default: intelligence/outputs/)")
    parser.add_argument("--json-output", action="store_true",
                        help="Output full intelligence JSON to stdout")

    args = parser.parse_args()

    # Load event
    event = load_event(args.event)

    # Determine format
    fmt = "all" if args.gen_all else args.format

    # Generate
    intelligence = generate_intelligence(event, formats=fmt)

    # Output
    if args.json_output:
        print(json.dumps(intelligence, ensure_ascii=False, indent=2))
        return

    output_dir = Path(args.output_dir) if args.output_dir else (INTELLIGENCE_DIR / "outputs")

    # Determine prefix from event source
    source_name = event.get("source", {}).get("name", "unknown").lower().replace(" ", "_")
    prefix = source_name

    save_intelligence(intelligence, output_dir, prefix=prefix)

    # Summary
    format_labels = {
        "analyst_note": "分析师简报",
        "executive_brief": "行政摘要",
        "weekly_insight": "周报洞察",
        "wechat_draft": "公众号草稿",
        "moments": "朋友圈文案",
    }
    print(f"\n已生成 {len(intelligence['format_outputs'])} 种格式:")
    for fmt_name, fmt_data in intelligence["format_outputs"].items():
        label = format_labels.get(fmt_name, fmt_name)
        wc = fmt_data.get("word_count", 0)
        print(f"  - {label}: {wc}字")


if __name__ == "__main__":
    main()
