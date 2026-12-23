import random

SUITS = ["♠", "♥", "♦", "♣"]
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]


def calc_score(hand):
    """計算手牌點數，A 自動依總點數調整為 11 或 1 點"""
    total = 0
    aces = 0
    for card in hand:
        if card == "??":
            continue
        rank = card[1:]
        if rank in ("J", "Q", "K"):
            total += 10
        elif rank == "A":
            total += 11
            aces += 1
        else:
            total += int(rank)
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


class BlackjackRoom:
    def __init__(self, room_id, mode="solo"):
        self.room_id = room_id
        self.mode = mode
        self.status = "waiting"  # waiting / playing / game_over
        self.deck = []
        self.dealer_hand = []
        self.players = []
        self.turn_index = 0
        self.message = "等待玩家加入，輸入 bet <金額> 調整下注，輸入 ready 準備完成（全員準備後自動開局）。"

    def _reset_deck(self):
        self.deck = [f"{s}{r}" for s in SUITS for r in RANKS]
        random.shuffle(self.deck)

    def _draw_card(self):
        if not self.deck:
            self._reset_deck()
        return self.deck.pop()

    def _find_player(self, writer):
        for p in self.players:
            if p["writer"] == writer:
                return p
        return None

    def add_player(self, writer, name):
        self.players.append({
            "writer": writer,
            "name": name,
            "hand": [],
            "chips": 1000,
            "base_bet": 100,
            "bet": 100,
            "ready": False,
            "done": False,
            "surrendered": False,
            "five_card": False,
            "result": ""
        })
        if self.mode == "multi":
            ready_count = sum(1 for p in self.players if p["ready"])
            self.message = f"{name} 加入了房間！（目前準備進度：{ready_count}/{len(self.players)} 人）"
        else:
            self.message = f"{name} 加入了房間！"

    def remove_player(self, writer):
        """移除玩家；若房間變空回傳 True"""
        idx = None
        for i, p in enumerate(self.players):
            if p["writer"] == writer:
                idx = i
                break
        if idx is None:
            return len(self.players) == 0

        leaving = self.players.pop(idx)
        if not self.players:
            return True

        prefix = f"{leaving['name']} 離開了房間。"
        if self.status == "playing":
            if idx < self.turn_index:
                self.turn_index -= 1
                self.message = prefix
            elif idx == self.turn_index:
                self._check_turn_or_settle(prefix=prefix)
            else:
                self.message = prefix
        else:
            if self.mode == "multi":
                if len(self.players) >= 2 and all(p["ready"] for p in self.players):
                    self.start_round()
                    return False
                elif len(self.players) == 1 and self.players[0]["ready"]:
                    self.players[0]["ready"] = False
                    self.message = f"{prefix} 已重置準備狀態。"
                    return False
            self.message = prefix
        return False

    def set_bet(self, writer, amount):
        """開局前或結算後設定下注金額（歸零時可依下局 500 救濟金預先改注）"""
        if self.status == "playing":
            return "牌局進行中無法更改下注金額！"

        player = self._find_player(writer)
        if not player:
            return "找不到玩家資料！"

        try:
            amount = int(amount)
        except (TypeError, ValueError):
            return "下注金額必須為正整數！"

        if amount <= 0:
            return "下注金額必須大於 0！"

        is_broke = (player["chips"] <= 0)
        available = 500 if is_broke else player["chips"]
        if amount > available:
            if is_broke:
                return "籌碼歸零，開新局將發放 500 救濟金，下局下注上限為 500！"
            return f"籌碼不足！目前剩餘籌碼：{player['chips']}"

        player["base_bet"] = amount
        player["bet"] = amount
        if is_broke:
            self.message = f"{player['name']} 已預先將下局下注調整為 {amount}（開新局將自動發放 500 救濟金）。"
        else:
            self.message = f"{player['name']} 將下注金額調整為 {amount}。"
        return None

    def toggle_ready(self, writer):
        """切換玩家準備狀態；全員準備完成後自動開局"""
        if self.status == "playing":
            return "牌局進行中，無需準備！"

        player = self._find_player(writer)
        if not player:
            return "找不到玩家資料！"

        if self.mode == "solo":
            self.start_round()
            return None

        player["ready"] = not player["ready"]
        ready_count = sum(1 for p in self.players if p["ready"])
        total = len(self.players)

        if ready_count == total:
            self.start_round()
        else:
            state_str = "已準備完成" if player["ready"] else "取消準備"
            self.message = f"{player['name']} {state_str}（準備進度：{ready_count}/{total} 人，全員準備後自動開局）。"
        return None

    def start_round(self):
        """發牌開始新一局（含自動扣款與破產救濟）"""
        self._reset_deck()
        self.status = "playing"
        self.turn_index = 0
        self.dealer_hand = [self._draw_card(), self._draw_card()]

        relief_names = []
        for p in self.players:
            p["hand"] = []
            p["ready"] = False
            p["done"] = False
            p["surrendered"] = False
            p["five_card"] = False
            p["result"] = ""

            # 籌碼歸零自動發放 500 破產救濟金
            if p["chips"] <= 0:
                p["chips"] = 500
                relief_names.append(p["name"])

            # 依玩家設定的下注額扣款（若超過現有籌碼則自動壓滿）
            bet = min(p["base_bet"], p["chips"])
            p["bet"] = bet
            p["chips"] -= bet

            p["hand"] = [self._draw_card(), self._draw_card()]
            if calc_score(p["hand"]) == 21:
                p["done"] = True
                p["result"] = "Blackjack!"

        prefix = f"已發放破產救濟金 500 給：{', '.join(relief_names)}。" if relief_names else "全員準備完成，新的一局開始！"
        self._check_turn_or_settle(prefix=prefix)

    def _get_turn_player(self, writer):
        if self.status != "playing":
            return None, "目前尚未開局或本局已結束！"
        if not (0 <= self.turn_index < len(self.players)):
            return None, "回合狀態異常！"
        player = self.players[self.turn_index]
        if player["writer"] != writer:
            return None, f"現在輪到 {player['name']} 行動，請稍候！"
        return player, None

    def _check_turn_or_settle(self, prefix=""):
        """跳過已完成行動的玩家；若全部完成則直接進入莊家補牌與結算"""
        while self.turn_index < len(self.players) and self.players[self.turn_index]["done"]:
            self.turn_index += 1

        if self.turn_index >= len(self.players):
            self._settle_round()
        else:
            curr = self.players[self.turn_index]["name"]
            self.message = f"{prefix} 目前輪到 {curr} 行動。".strip()

    def _advance_turn(self, prefix=""):
        self.turn_index += 1
        self._check_turn_or_settle(prefix=prefix)

    def hit(self, writer):
        p, err = self._get_turn_player(writer)
        if err:
            return err

        p["hand"].append(self._draw_card())
        score = calc_score(p["hand"])

        if score > 21:
            p["done"] = True
            p["result"] = "爆牌"
            self._advance_turn(prefix=f"{p['name']} 爆牌了（{score} 點）！")
        elif len(p["hand"]) >= 5:
            p["done"] = True
            p["five_card"] = True
            p["result"] = "過五關！"
            self._advance_turn(prefix=f"{p['name']} 達成過五關（{score} 點）！")
        elif score == 21:
            p["done"] = True
            self._advance_turn(prefix=f"{p['name']} 湊滿 21 點自動停牌！")
        else:
            self.message = f"{p['name']} 要了一張牌，目前 {score} 點。"
        return None

    def stand(self, writer):
        p, err = self._get_turn_player(writer)
        if err:
            return err

        score = calc_score(p["hand"])
        if score < 17:
            return f"目前僅 {score} 點，未滿 17 點不可停牌！"

        p["done"] = True
        self._advance_turn(prefix=f"{p['name']} 選擇停牌（{score} 點）。")
        return None

    def double_down(self, writer):
        p, err = self._get_turn_player(writer)
        if err:
            return err

        if len(p["hand"]) != 2:
            return "只能在剛發完前 2 張牌時使用雙倍下注！"
        if p["chips"] < p["bet"]:
            return f"籌碼不足（還需 {p['bet']}，目前剩餘 {p['chips']}），無法雙倍下注！"

        p["chips"] -= p["bet"]
        p["bet"] *= 2
        p["hand"].append(self._draw_card())
        p["done"] = True

        score = calc_score(p["hand"])
        if score > 21:
            p["result"] = "爆牌"
            self._advance_turn(prefix=f"{p['name']} 雙倍下注後爆牌（{score} 點）！")
        else:
            self._advance_turn(prefix=f"{p['name']} 雙倍下注補牌，停在 {score} 點。")
        return None

    def surrender(self, writer):
        p, err = self._get_turn_player(writer)
        if err:
            return err

        if len(p["hand"]) != 2:
            return "只能在剛發完前 2 張牌時投降！"

        refund = p["bet"] // 2
        p["chips"] += refund
        p["surrendered"] = True
        p["done"] = True
        p["result"] = f"投降 (退回 {refund})"
        self._advance_turn(prefix=f"{p['name']} 選擇投降，退回 {refund} 籌碼。")
        return None

    def _settle_round(self):
        """莊家補牌至至少 17 點並計算各玩家籌碼輸贏"""
        self.status = "game_over"
        self.turn_index = -1

        has_active_player = any(
            not p["surrendered"] and calc_score(p["hand"]) <= 21
            for p in self.players
        )
        if has_active_player:
            while calc_score(self.dealer_hand) < 17:
                self.dealer_hand.append(self._draw_card())

        dealer_score = calc_score(self.dealer_hand)
        dealer_is_bj = (len(self.dealer_hand) == 2 and dealer_score == 21)

        for p in self.players:
            p["ready"] = False
            if p["surrendered"]:
                if p["chips"] <= 0:
                    p["base_bet"] = 100
                continue

            bet = p["bet"]
            p_score = calc_score(p["hand"])
            p_is_bj = (len(p["hand"]) == 2 and p_score == 21)

            if p_score > 21:
                p["result"] = f"爆牌 (-{bet})"
            elif p["five_card"]:
                win = bet * 2
                p["chips"] += bet + win
                p["result"] = f"過五關勝！(+{win})"
            elif p_is_bj and not dealer_is_bj:
                win = int(bet * 1.5)
                p["chips"] += bet + win
                p["result"] = f"Blackjack 勝！(+{win})"
            elif dealer_is_bj and not p_is_bj:
                p["result"] = f"莊家 Blackjack 勝 (-{bet})"
            elif dealer_score > 21 or p_score > dealer_score:
                p["chips"] += bet * 2
                p["result"] = f"玩家勝 (+{bet})"
            elif p_score == dealer_score:
                p["chips"] += bet
                p["result"] = "平手 (退回籌碼)"
            else:
                p["result"] = f"莊家勝 (-{bet})"

            # 破產玩家重置預設注碼為 100，避免下局自動梭哈
            if p["chips"] <= 0:
                p["base_bet"] = 100

        if self.mode == "multi":
            self.message = f"本局結算完成！莊家最終點數為 {dealer_score} 點。請調整下注後輸入 ready 準備下一局。"
        else:
            self.message = f"本局結算完成！莊家最終點數為 {dealer_score} 點。"

    def to_dict(self):
        if self.status == "playing" and len(self.dealer_hand) >= 2:
            dealer_hand_view = [self.dealer_hand[0], "??"]
            dealer_score_view = f"{calc_score([self.dealer_hand[0]])}+?"
        else:
            dealer_hand_view = list(self.dealer_hand)
            dealer_score_view = calc_score(self.dealer_hand)

        players_view = []
        for idx, p in enumerate(self.players):
            players_view.append({
                "name": p["name"],
                "hand": list(p["hand"]),
                "score": calc_score(p["hand"]),
                "chips": p["chips"],
                "bet": p["bet"],
                "ready": p["ready"],
                "is_turn": (self.status == "playing" and idx == self.turn_index),
                "result": p["result"]
            })

        return {
            "type": "state",
            "mode": self.mode,
            "room_id": self.room_id,
            "status": self.status,
            "dealer_hand": dealer_hand_view,
            "dealer_score": dealer_score_view,
            "players": players_view,
            "message": self.message
        }