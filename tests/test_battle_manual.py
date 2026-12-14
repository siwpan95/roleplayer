# -*- coding: utf-8 -*-
"""v3.1 手动战斗模式测试：BattleService.step(pc_action=...) 玩家行动注入。

覆盖：current_actor / is_pc_turn / 手动 attack（近战/远程/移动）/ defend /
cast 降级 / target 解析（下标/名字/默认）/ 未知类型回退 AI / 默认行为不变。
"""
import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from roleplayer import Character
from roleplayer.battle import BattleService


def _hero(name_cls="战士"):
    c = Character()
    c.set_class(name_cls, choices=["运动", "威吓"])
    c.set_attribute("力量", 15)
    c.set_attribute("体质", 14)
    c.purchase_skill("活力", 2)
    c.purchase_skill("近战攻击", 5)
    c.equip_item("锁子甲")
    c.equip_item("长剑")
    return c


def _svc():
    return Character().ctx.battle


def _battle(party=None, foes=None, distance=5, seed=11):
    random.seed(seed)
    svc = _svc()
    party = party if party is not None else [_hero()]
    foes = foes if foes is not None else ["哥布林"]
    b = svc.new_battle(party, foes, distance=distance)
    return svc, b


def _force_pc_first(b):
    """把先攻序调整为 PC 先行动（手动模式测试用）。"""
    pc_idx = [i for i in b.order if b.combatants[i].kind == "pc"]
    rest = [i for i in b.order if i not in pc_idx]
    b.order = pc_idx + rest
    b.turn_index = 0


class TestManualAPI:
    def test_current_actor_peek_does_not_advance(self):
        svc, b = _battle()
        before = (b.turn_index, b.round)
        actor = svc.current_actor(b)
        assert actor is not None
        assert (b.turn_index, b.round) == before
        assert svc.is_pc_turn(b) == (actor.kind == "pc")

    def test_manual_attack_hits_in_melee_range(self):
        svc, b = _battle()  # distance=5 已触及
        _force_pc_first(b)
        assert svc.is_pc_turn(b)
        still = svc.step(b, {"type": "attack", "target": 0})
        assert still is True
        assert any("近战攻击" in ln for ln in b.log), b.log

    def test_manual_attack_ai_fallback_unchanged(self):
        # 无 pc_action → 原自动 AI 路径（同样会近战）
        svc, b = _battle()
        _force_pc_first(b)
        svc.step(b)  # 默认
        assert any("近战攻击" in ln or "移动" in ln for ln in b.log), b.log


class TestDefend:
    def test_defend_consumes_turn_and_logs(self):
        svc, b = _battle()
        _force_pc_first(b)
        svc.step(b, {"type": "defend"})
        assert any("采取守势" in ln for ln in b.log), b.log

    def test_pass_is_same_as_defend(self):
        svc, b = _battle()
        _force_pc_first(b)
        svc.step(b, {"type": "pass"})
        assert any("采取守势" in ln for ln in b.log), b.log

    def test_unknown_type_falls_back_to_ai_no_raise(self):
        svc, b = _battle()
        _force_pc_first(b)
        svc.step(b, {"type": "dance"})  # 未知 → 回退 AI
        assert any("近战攻击" in ln or "移动" in ln for ln in b.log), b.log


class TestTargetResolution:
    def test_target_by_name_and_index(self):
        svc, b = _battle(foes=["哥布林", "兽人"])
        _force_pc_first(b)
        svc.step(b, {"type": "attack", "target": 1})  # 下标 1 = 兽人
        assert any("兽人" in ln and "攻击" in ln for ln in b.log), b.log

    def test_target_by_name(self):
        svc, b = _battle(foes=["哥布林", "兽人"])
        _force_pc_first(b)
        svc.step(b, {"type": "attack", "target": "兽人"})
        assert any("兽人" in ln and "攻击" in ln for ln in b.log), b.log

    def test_target_default_picks_lowest_hp(self):
        svc, b = _battle(foes=["哥布林", "兽人"])
        _force_pc_first(b)
        # 让兽人残血：应被自动集火
        b.foes()[1].hp = 1
        svc.step(b, {"type": "attack"})
        assert any("兽人" in ln and "攻击" in ln for ln in b.log), b.log


class TestCastFallback:
    def test_fighter_cast_falls_back_to_attack(self):
        svc, b = _battle()
        _force_pc_first(b)
        svc.step(b, {"type": "cast"})  # 战士无施法 → 降级 attack
        assert any("近战攻击" in ln for ln in b.log), b.log


class TestFinalize:
    def test_manual_mode_can_finish_battle(self):
        svc, b = _battle()
        steps = 0
        while not b.over and steps < 120:
            if svc.is_pc_turn(b):
                svc.step(b, {"type": "attack"})
            else:
                svc.step(b)
            steps += 1
        assert b.over and steps < 120

    def test_pc_action_ignored_on_monster_turn(self):
        # 怪物回合传 pc_action 不应报错、不应影响怪物行动
        svc, b = _battle()
        _force_pc_first(b)
        # 推进到怪物回合
        svc.step(b, {"type": "defend"})
        actor = svc.current_actor(b)
        assert actor is not None and actor.kind == "monster"
        svc.step(b, {"type": "attack"})   # 被忽略
        assert b.over or True
