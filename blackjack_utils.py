import random

SUITS = ['♠', '♥', '♦', '♣']
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']

def calc_score(hand):
    """計算手牌點數，A 可自動從 11 點降為 1 點避免爆牌"""
    score = 0
    aces = 0
    for card in hand:
        rank = card[1:]
        if rank in ['J', 'Q', 'K']:
            score += 10
        elif rank == 'A':
            score += 11
            aces += 1
        else:
            score += int(rank)
    while score > 21 and aces > 0:
        score -= 10
        aces -= 1
    return score

class BlackjackRoom:
    def __init__(self, room_id, mode="multi"):
        self.room_id = room_id
        self.mode = mode          # "solo" 或 "multi"
        self.players = []         # 玩家列表: [{"id", "name", "writer", "hand", "status", "result"}]
        self.deck = []
        self.dealer_hand = []
        self.status = "waiting"   # "waiting" (等待中), "playing" (對戰中), "game_over" (已結算)
        self.turn_idx = 0
        self.message = "等待玩家加入中..."

    def add_player(self, writer, name):
        self.players.append({
            "id": id(writer),
            "name": name,
            "writer": writer,
            "hand": [],
            "status": "waiting",
            "result": ""
        })
        self.message = f"【{name}】加入了房間！（目前 {len(self.players)} 人）"

    def remove_player(self, writer):
        """移除離開的玩家，若房間變空則回傳 True"""
        target_id = id(writer)
        idx = next((i for i, p in enumerate(self.players) if p["id"] == target_id), -1)
        if idx == -1:
            return len(self.players) == 0

        removed_name = self.players[idx]["name"]
        self.players.pop(idx)

        if len(self.players) == 0:
            return True

        self.message = f"【{removed_name}】已離開房間。"
        if self.status == "playing":
            if idx < self.turn_idx:
                self.turn_idx -= 1
            elif idx == self.turn_idx:
                self._advance_turn()
        return False

    def start_round(self):
        """洗牌並發給房內所有玩家與莊家初始兩張牌"""
        if not self.players:
            return
        self.deck = [f"{s}{r}" for s in SUITS for r in RANKS]
        random.shuffle(self.deck)
        self.dealer_hand = [self.deck.pop(), self.deck.pop()]

        for p in self.players:
            p["hand"] = [self.deck.pop(), self.deck.pop()]
            p["result"] = ""
            if calc_score(p["hand"]) == 21:
                p["status"] = "blackjack"
            else:
                p["status"] = "playing"

        self.status = "playing"
        self.turn_idx = 0
        self.message = "新牌局開始！莊家已發牌。"
        self._advance_turn()

    def _advance_turn(self):
        """尋找下一位還在 playing 的玩家；若全部結束則輪到莊家"""
        while self.turn_idx < len(self.players) and self.players[self.turn_idx]["status"] != "playing":
            self.turn_idx += 1

        if self.turn_idx >= len(self.players):
            self._dealer_settle()
        else:
            curr_player = self.players[self.turn_idx]["name"]
            self.message += f" 輪到【{curr_player}】行動。"

    def hit(self, writer):
        """輪到的玩家要牌；若非該玩家回合則回傳錯誤訊息字串"""
        if self.status != "playing":
            return "目前不在對戰回合中。"
        curr = self.players[self.turn_idx]
        if curr["id"] != id(writer):
            return f"還沒輪到你！目前是【{curr['name']}】的回合。"

        curr["hand"].append(self.deck.pop())
        score = calc_score(curr["hand"])

        if score > 21:
            curr["status"] = "bust"
            self.message = f"【{curr['name']}】抽牌後 {score} 點，爆牌了！"
            self.turn_idx += 1
            self._advance_turn()
        elif score == 21:
            curr["status"] = "stand"
            self.message = f"【{curr['name']}】湊滿 21 點，自動停牌！"
            self.turn_idx += 1
            self._advance_turn()
        else:
            self.message = f"【{curr['name']}】抽了一張牌（目前 {score} 點）。"
        return None

    def stand(self, writer):
        """輪到的玩家停牌（未滿 17 點不可停牌）"""
        if self.status != "playing":
            return "目前不在對戰回合中。"
        curr = self.players[self.turn_idx]
        if curr["id"] != id(writer):
            return f"還沒輪到你！目前是【{curr['name']}】的回合。"

        score = calc_score(curr["hand"])
        if score < 17:
            return "你目前未滿 17 點，依規定不可停牌，請輸入 hit 繼續要牌！"

        curr["status"] = "stand"
        self.message = f"【{curr['name']}】選擇停牌（{score} 點）。"
        self.turn_idx += 1
        self._advance_turn()
        return None

    def _dealer_settle(self):
        """所有玩家行動完畢，莊家自動補牌至 17 點以上並結算所有人勝負"""
        self.status = "game_over"
        while calc_score(self.dealer_hand) < 17:
            self.dealer_hand.append(self.deck.pop())

        d_score = calc_score(self.dealer_hand)
        for p in self.players:
            p_score = calc_score(p["hand"])
            if p["status"] == "bust":
                p["result"] = "爆牌 (莊家勝)"
            elif d_score > 21:
                p["result"] = "莊家爆牌，你贏了！"
            elif p_score > d_score:
                p["result"] = f"獲勝 ({p_score} vs {d_score})"
            elif p_score < d_score:
                p["result"] = f"落敗 ({p_score} vs {d_score})"
            else:
                p["result"] = f"平手 ({p_score} 點)"

        self.message = f"本局結算完成！莊家最終點數為 {d_score} 點。"

    def to_dict(self):
        """匯出房間完整狀態供廣播使用"""
        if self.status == "game_over":
            dealer_show = self.dealer_hand
            dealer_score = calc_score(self.dealer_hand)
        elif self.status == "waiting":
            dealer_show = []
            dealer_score = "-"
        else:
            dealer_show = [self.dealer_hand[0], "??"]
            dealer_score = "?"

        current_turn_id = None
        if self.status == "playing" and self.turn_idx < len(self.players):
            current_turn_id = self.players[self.turn_idx]["id"]

        players_info = []
        for p in self.players:
            players_info.append({
                "id": p["id"],
                "name": p["name"],
                "hand": p["hand"],
                "score": calc_score(p["hand"]) if p["hand"] else 0,
                "status": p["status"],
                "result": p["result"],
                "is_turn": (p["id"] == current_turn_id)
            })

        return {
            "type": "state",
            "room_id": self.room_id,
            "mode": self.mode,
            "status": self.status,
            "dealer_hand": dealer_show,
            "dealer_score": dealer_score,
            "players": players_info,
            "message": self.message
        }
