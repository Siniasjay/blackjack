import argparse
import asyncio
import json
from blackjack_utils import BlackjackRoom

ROOMS = {}          # room_id -> BlackjackRoom
NEXT_ROOM_NUM = 101


async def send_json(writer, payload):
    data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
    writer.write(data)
    await writer.drain()


async def broadcast_room(room):
    """將房間最新牌局狀態廣播給房內所有玩家"""
    state = room.to_dict()
    for p in list(room.players):
        try:
            await send_json(p["writer"], state)
        except (ConnectionError, OSError):
            pass


async def handle_client(reader, writer):
    global NEXT_ROOM_NUM
    address = writer.get_extra_info("peername")
    print(f"Accepted connection from {address}")
    current_room = None

    try:
        while True:
            raw_line = await reader.readline()
            if not raw_line:
                print(f"Client {address} disconnected")
                break

            req = json.loads(raw_line.decode("utf-8"))
            action = req.get("action", "")
            print(f"From {address} (Room {current_room.room_id if current_room else 'Lobby'}): {req}")

            # 1. 取得多人房間列表
            if action == "list_rooms":
                room_list = []
                for rid, r in ROOMS.items():
                    if r.mode == "multi":
                        if r.status == "waiting":
                            status_text = "等待中"
                        elif r.status == "playing":
                            status_text = "對戰中"
                        else:
                            status_text = "本局結束(可加入)"
                        room_list.append({
                            "room_id": rid,
                            "host": r.players[0]["name"] if r.players else "無",
                            "count": len(r.players),
                            "status": status_text
                        })
                await send_json(writer, {"type": "room_list", "rooms": room_list})

            # 2. 建立房間 (單人 solo 或 多人 multi)
            elif action == "create_room":
                if current_room:
                    if current_room.remove_player(writer):
                        ROOMS.pop(current_room.room_id, None)

                mode = req.get("mode", "solo")
                name = req.get("name", "玩家")
                rid = str(NEXT_ROOM_NUM)
                NEXT_ROOM_NUM += 1

                room = BlackjackRoom(rid, mode=mode)
                room.add_player(writer, name)
                ROOMS[rid] = room
                current_room = room

                # 單人模式直接自動開局；多人模式等待全員 ready
                if mode == "solo":
                    room.start_round()
                await broadcast_room(room)

            # 3. 加入既有多人房間
            elif action == "join_room":
                rid = str(req.get("room_id", "")).strip()
                name = req.get("name", "玩家")
                room = ROOMS.get(rid)

                if not room or room.mode != "multi":
                    await send_json(writer, {"type": "error", "message": f"找不到多人房號 {rid}！"})
                elif room.status == "playing":
                    await send_json(writer, {"type": "error", "message": f"房間 {rid} 正在對戰中，請稍候再加入！"})
                elif len(room.players) >= 4:
                    await send_json(writer, {"type": "error", "message": f"房間 {rid} 已滿（上限 4 人）！"})
                else:
                    if current_room:
                        if current_room.remove_player(writer):
                            ROOMS.pop(current_room.room_id, None)
                    room.add_player(writer, name)
                    current_room = room
                    await broadcast_room(room)

            # 4. 離開目前房間回到大廳
            elif action == "leave":
                if current_room:
                    is_empty = current_room.remove_player(writer)
                    if is_empty:
                        ROOMS.pop(current_room.room_id, None)
                    else:
                        await broadcast_room(current_room)
                    current_room = None
                await send_json(writer, {"type": "left"})

            # 5. 房內遊戲指令 (bet / ready / start / new / hit / stand / double / surrender)
            elif current_room:
                if action == "bet":
                    err = current_room.set_bet(writer, req.get("amount"))
                    if err:
                        await send_json(writer, {"type": "error", "message": err})
                    else:
                        await broadcast_room(current_room)
                elif action == "ready":
                    err = current_room.toggle_ready(writer)
                    if err:
                        await send_json(writer, {"type": "error", "message": err})
                    else:
                        await broadcast_room(current_room)
                elif action in ("start", "new"):
                    if current_room.status == "playing":
                        await send_json(writer, {"type": "error", "message": "牌局進行中，無法重新開始！"})
                    elif current_room.mode == "multi":
                        await send_json(writer, {"type": "error", "message": "多人模式請輸入 ready 準備完成，全員準備後會自動開局！"})
                    else:
                        current_room.start_round()
                        await broadcast_room(current_room)
                elif action == "hit":
                    err = current_room.hit(writer)
                    if err:
                        await send_json(writer, {"type": "error", "message": err})
                    else:
                        await broadcast_room(current_room)
                elif action == "stand":
                    err = current_room.stand(writer)
                    if err:
                        await send_json(writer, {"type": "error", "message": err})
                    else:
                        await broadcast_room(current_room)
                elif action == "double":
                    err = current_room.double_down(writer)
                    if err:
                        await send_json(writer, {"type": "error", "message": err})
                    else:
                        await broadcast_room(current_room)
                elif action == "surrender":
                    err = current_room.surrender(writer)
                    if err:
                        await send_json(writer, {"type": "error", "message": err})
                    else:
                        await broadcast_room(current_room)
                else:
                    await send_json(writer, {"type": "error", "message": "無效的遊戲指令。"})

    except (ConnectionError, OSError, json.JSONDecodeError) as exc:
        print(f"Client {address} error: {exc}")
    finally:
        if current_room:
            is_empty = current_room.remove_player(writer)
            if is_empty:
                ROOMS.pop(current_room.room_id, None)
            else:
                await broadcast_room(current_room)
        writer.close()
        try:
            await writer.wait_closed()
        except (ConnectionError, OSError):
            pass


async def main():
    parser = argparse.ArgumentParser(description="Async Multiplayer Blackjack server")
    parser.add_argument("host", help="IP or hostname")
    parser.add_argument("-p", type=int, default=1060, help="TCP port")
    args = parser.parse_args()

    server = await asyncio.start_server(handle_client, args.host, args.p, limit=8192)
    for sock in server.sockets:
        print(f"Listening at {sock.getsockname()}")

    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServer stopped")