import argparse
import json
import os
import random
import socket
import threading

BANNER = r"""
====================================================
    ____  _            _     _            _    
   | __ )| | __ _  ___| | __(_) __ _  ___| | __
   |  _ \| |/ _` |/ __| |/ /| |/ _` |/ __| |/ /
   | |_) | | (_| | (__|   < | | (_| | (__|   < 
   |____/|_|\__,_|\___|_|\_\/ |\__,_|\___|_|\_\
                          |__/                 
         ★ 21 點單人 / 多人連線對戰系統 ★
====================================================
"""


class BlackjackClient:
    def __init__(self, address):
        self.address = address
        self.sock = None
        self.sock_file = None
        self.nickname = ""
        self.running = True

        # 畫面與狀態管理
        self.in_room = False
        self.viewing_rules = False
        self.current_state = None
        self.room_list = []
        self.last_error = ""
        self.event = threading.Event()

    def clear_screen(self):
        os.system('cls' if os.name == 'nt' else 'clear')

    def send_action(self, payload):
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        self.sock.sendall(data)

    def render_cards(self, hand):
        if not hand:
            return "  (尚未發牌)"
        lines = ["", "", "", "", ""]
        for card in hand:
            if card == "??":
                art = ["+-----+", "|?    |", "|  ?  |", "|    ?|", "+-----+"]
            else:
                suit, rank = card[0], card[1:]
                art = ["+-----+", f"|{rank:<2}   |", f"|  {suit}  |", f"|   {rank:>2}|", "+-----+"]
            for i in range(5):
                lines[i] += art[i] + "  "
        return "\n".join(lines)

    def print_board(self):
        state = self.current_state
        if not state or self.viewing_rules:
            return

        self.clear_screen()
        mode_str = "單人模式" if state["mode"] == "solo" else f"多人房間 (房號: {state['room_id']})"
        print("=" * 68)
        print(f" 【{mode_str}】  玩家暱稱：{self.nickname}")
        print("=" * 68)
        print(f" 莊家手牌 (點數: {state['dealer_score']})")
        print(self.render_cards(state['dealer_hand']))
        print("-" * 68)

        show_ready = (state["mode"] == "multi" and state["status"] in ("waiting", "game_over"))
        for p in state['players']:
            ready_tag = (" [已準備]" if p.get("ready") else " [未準備]") if show_ready else ""
            turn_tag = " ◀ [目前輪到此玩家]" if p['is_turn'] else ""
            result_tag = f" 【結果: {p['result']}】" if p['result'] else ""
            chips = p.get('chips', 1000)
            bet = p.get('bet', 100)
            print(f" 玩家：{p['name']}{ready_tag} | 籌碼: {chips} | 下注: {bet} | 點數: {p['score']}{turn_tag}{result_tag}")
            print(self.render_cards(p['hand']))
            print("-" * 68)

        print(f" 系統訊息: {state['message']}")
        if self.last_error:
            print(f" 提示警告: {self.last_error}")
            self.last_error = ""
        print("=" * 68)

        if state["mode"] == "multi" and state["status"] in ("waiting", "game_over"):
            print("準備階段！bet <金額> 改注 / ready 準備或取消 / rules 規則 / menu 回大廳 > ", end="", flush=True)
        elif state["status"] == "waiting":
            print("等待中！bet <金額> 下注 / start 開始 / rules 規則 / menu 回大廳 > ", end="", flush=True)
        elif state["status"] == "game_over":
            print("本局結束！bet <金額> 改注 / new 開新局 / rules 規則 / menu 回大廳 > ", end="", flush=True)
        else:
            print("指令 (hit / stand / double 雙倍 / surrender 投降 / rules / menu) > ", end="", flush=True)

    def show_rules(self):
        self.viewing_rules = True
        self.clear_screen()
        print("=" * 68)
        print("                      【 21 點進階遊戲規則 】")
        print("=" * 68)
        print("1. 目標：讓手牌總點數盡量接近 21 點，超過則爆牌。")
        print("2. 點數：2~10 依牌面；J/Q/K 為 10 點；A 可算 11 或 1 點。")
        print("3. 籌碼與下注：")
        print("   - 初始籌碼 1000，每局預設下注 100，開局前可輸入 bet <金額> 調整。")
        print("   - 籌碼歸零時，可預先設定下局注碼（上限 500），開新局自動補 500 救濟金。")
        print("4. 多人準備機制：")
        print("   - 多人房間須輸入 ready 切換準備狀態，全員 [已準備] 後自動發牌。")
        print("5. 行動指令：")
        print("   - hit       ：向莊家再要一張牌。")
        print("   - stand     ：停止要牌（玩家與莊家未滿 17 點不可停牌）。")
        print("   - double    ：雙倍下注（限前 2 張牌且籌碼足夠，強制補 1 張即停牌）。")
        print("   - surrender ：投降（限前 2 張牌，結束本局並退回一半下注籌碼）。")
        print("6. 特殊賠率：")
        print("   - 一般勝 1 倍 / 天生 21 點 (Blackjack) 1.5 倍 / 過五關 2 倍。")
        print("=" * 68)
        input("\n按 Enter 鍵返回...")
        self.viewing_rules = False

    def listen_server(self):
        """背景執行緒：持續接收伺服器的廣播與回應"""
        try:
            while self.running:
                line = self.sock_file.readline()
                if not line:
                    if self.running:
                        print("\n與伺服器中斷連線。")
                    self.running = False
                    self.event.set()
                    break

                msg = json.loads(line)
                mtype = msg.get("type")

                if mtype == "state":
                    self.current_state = msg
                    self.in_room = True
                    self.event.set()
                    self.print_board()
                elif mtype == "room_list":
                    self.room_list = msg.get("rooms", [])
                    self.event.set()
                elif mtype == "left":
                    self.in_room = False
                    self.current_state = None
                    self.event.set()
                elif mtype == "error":
                    self.last_error = msg.get("message", "")
                    self.event.set()
                    if self.in_room:
                        self.print_board()
        except (ConnectionError, OSError):
            self.running = False
            self.event.set()

    def join_room_menu(self):
        """向伺服器查詢目前可加入的多人房間（支援按 r 刷新與失敗自動重整）"""
        while self.running:
            self.event.clear()
            self.send_action({"action": "list_rooms"})
            self.event.wait(timeout=2.0)

            if not self.running:
                return

            self.clear_screen()
            print("=" * 56)
            print("               【 多人模式 - 房間列表 】")
            print("=" * 56)
            if not self.room_list:
                print(" 目前沒有任何多人房間，可輸入 r 刷新或返回大廳建立新房間！")
                print("=" * 56)
                cmd = input("輸入 r 刷新列表 / 直接按 Enter 返回大廳: ").strip().lower()
                if cmd == "r":
                    continue
                return

            print(f" {'房號':<8} | {'房主':<12} | {'人數':<8} | {'狀態'}")
            print("-" * 56)
            for r in self.room_list:
                print(f" {r['room_id']:<8} | {r['host']:<12} | {r['count']}/4 人   | {r['status']}")
            print("=" * 56)

            rid = input("請輸入要加入的房號 (輸入 r 刷新 / 直接按 Enter 返回大廳): ").strip()
            if not self.running or not rid:
                return
            if rid.lower() == "r":
                continue

            self.last_error = ""
            self.event.clear()
            self.send_action({"action": "join_room", "room_id": rid, "name": self.nickname})
            self.event.wait(timeout=2.0)

            if self.in_room:
                return

            if self.last_error:
                input(f"\n加入失敗：{self.last_error} (按 Enter 重新整理列表)...")
                self.last_error = ""

    def room_loop(self):
        """在房間內的輸入互動迴圈"""
        while self.running and self.in_room:
            cmd = input("").strip().lower()
            if not self.running or not self.in_room:
                break
            if not cmd:
                self.print_board()
                continue

            if cmd == "rules":
                self.show_rules()
                self.print_board()
            elif cmd in ("menu", "leave"):
                self.event.clear()
                self.send_action({"action": "leave"})
                self.event.wait(timeout=2.0)
                break
            elif cmd == "quit":
                self.running = False
                break
            elif cmd == "bet" or cmd.startswith("bet "):
                parts = cmd.split()
                if len(parts) == 2 and parts[1].isdigit() and int(parts[1]) > 0:
                    self.send_action({"action": "bet", "amount": int(parts[1])})
                else:
                    self.last_error = "下注格式錯誤，請輸入正整數，例如：bet 200"
                    self.print_board()
            elif cmd in ("ready", "start", "hit", "stand", "double", "surrender", "new"):
                self.send_action({"action": cmd})
            else:
                self.last_error = f"無效指令 '{cmd}'"
                self.print_board()

    def lobby_loop(self):
        """主選單大廳"""
        while self.running:
            if self.in_room:
                self.room_loop()
                continue

            self.clear_screen()
            print(BANNER)
            print(f"  目前玩家暱稱：{self.nickname}")
            print("-" * 52)
            print("  [1] 單人模式 (立即開局 vs 自動莊家)")
            print("  [2] 多人模式 - 建立新房間")
            print("  [3] 多人模式 - 查看並加入房間")
            print("  [4] 遊戲規則說明")
            print("  [5] 離開程式")
            print("-" * 52)
            choice = input("請選擇功能 (1 ~ 5): ").strip()

            if choice == "1":
                self.event.clear()
                self.send_action({"action": "create_room", "mode": "solo", "name": self.nickname})
                self.event.wait(timeout=2.0)
            elif choice == "2":
                self.event.clear()
                self.send_action({"action": "create_room", "mode": "multi", "name": self.nickname})
                self.event.wait(timeout=2.0)
            elif choice == "3":
                self.join_room_menu()
            elif choice == "4":
                self.show_rules()
            elif choice == "5":
                self.running = False
                break

    def start(self):
        self.clear_screen()
        print(BANNER)
        nick = input("請輸入你的玩家暱稱 (直接按 Enter 隨機產生): ").strip()
        self.nickname = nick if nick else f"玩家{random.randint(10, 99)}"

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.sock.connect(self.address)
        except ConnectionRefusedError:
            print(f"\n連線失敗：無法連上 {self.address}，請確認 server_async.py 已啟動！")
            return

        self.sock_file = self.sock.makefile('r', encoding='utf-8')
        t = threading.Thread(target=self.listen_server, daemon=True)
        t.start()

        try:
            self.lobby_loop()
        finally:
            self.running = False
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.sock.close()
            t.join(timeout=0.5)
            if not t.is_alive():
                try:
                    self.sock_file.close()
                except OSError:
                    pass
            print("已離開遊戲，連線已關閉。")


def main():
    parser = argparse.ArgumentParser(description='Multiplayer Blackjack client')
    parser.add_argument('host', help='127.0.0.1')
    parser.add_argument('-p', type=int, default=1060, help='1060')
    args = parser.parse_args()

    client = BlackjackClient((args.host, args.p))
    client.start()


if __name__ == '__main__':
    main()