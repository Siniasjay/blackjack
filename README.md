# 多人連線 21 點系統(BlackJack)

## 作者
- 11403064A 黃翊凱
- 11403074A 潘冠名
- 11403077A 李名耀

---

## 專題簡介
本專題以 Python 實作單人與多人連線的終端機 21 點對戰系統，採主從式（Client-Server）架構。伺服器以非同步（`asyncio`）處理多房間 TCP 連線與即時廣播，客戶端採多執行緒搭配 ASCII 牌面互動，並透過 Pinggy SSH 通道突破內網限制，實現跨網連線。

---

## 功能特色
- **單人與多人多房間對戰**：支援單人模式與最多 4 人同房，可同時開設多組獨立牌桌。
- **房間列表與全員準備**：支援按 `r` 即時刷新房況、結算後加入，以及全員 `ready` 自動開局。
- **籌碼下注與破產救濟**：初始 1000 籌碼並可自由 `bet` 調注，歸零開新局自動補發 500 救濟金。
- **進階 21 點規則**：支援要牌、停牌（須大於等於 17 點）、雙倍下注（`double`）、投降（`surrender`）、過五關與 Blackjack 賠率。
- **ASCII 牌面與斷線防呆**：終端機繪製牌面並隱藏莊家暗牌，玩家斷線時自動推進回合與回收空房。

---

## 系統架構

![系統架構圖]<img width="4032" height="2268" alt="image" src="https://github.com/user-attachments/assets/167907a1-4613-4ec5-afcc-cdc30081b324" />
            <img width="1152" height="864" alt="Code_Generated_Image" src="https://github.com/user-attachments/assets/52a86895-8c47-449a-ac33-1ba5f374bb92" />



- **Client（`client.py`）**：多執行緒 TCP 終端機程式，負責指令輸入、背景接收廣播與繪製牌桌。
- **Server（`server_async.py` + `blackjack_utils.py`）**：以 `asyncio` 單執行緒事件迴圈管理多房間連線，牌局與籌碼資料直接存於記憶體，避免鎖死並確保公平性。
- **Pinggy 中繼站**：透過 SSH Port 443 反向隧道將外網 TCP 流量轉發至本機 `127.0.0.1:1060`。

---

## 協定設計

### 訊息格式
採 NDJSON（UTF-8 單行 JSON ＋ 換行符 `\n`）解決 TCP 黏包與切包問題。客戶端以 `action` 傳送指令（`list_rooms`、`create_room`、`join_room`、`bet`、`ready`、`hit`、`stand`、`double`、`surrender`、`leave`）；伺服器以 `type` 回傳結果（`room_list`、`state` 牌桌廣播、`left`、`error` 錯誤提示）。

### 範例
```json
// 客戶端
{"action": "bet", "amount": 300}
{"action": "ready"}

// 伺服器
{"type": "state", "room_id": "103", "status": "playing", "dealer_hand": ["♠4", "??"], "players": [...], "message": "全員準備完成，新的一局開始！"}
```

---

## 安裝與執行

### 需求
- Python 3.7+（全程使用標準函式庫：`asyncio`、`socket`、`threading`、`json`，免額外安裝套件）
- OpenSSH（外網連線時搭配 Pinggy 免費 TCP 通道使用）

### 安裝與啟動步驟
1. **啟動伺服器**：
   ```bash
   python server_async.py 127.0.0.1 -p 1060
   ```
2. **啟動客戶端（本機）**：
   ```bash
   python client.py 127.0.0.1 -p 1060
   ```
3. **（外網選用）開啟 Pinggy 通道**：
   ```bash
   ssh -p 443 -R0:127.0.0.1:1060 tcp@free.pinggy.io
   ```
4. **（外網選用）啟動客戶端**：
   ```bash
   python client.py <主機位址> -p <埠號>
   ```
   > 主機位址與埠號請依照 Pinggy 提供的資訊輸入。

---

## 測試結果

![測試結果截圖]<img width="1901" height="1130" alt="image" src="https://github.com/user-attachments/assets/9342eac6-8b05-4f43-be4d-719c2b8a8e5f" />
<img width="1902" height="1120" alt="image" src="https://github.com/user-attachments/assets/42e48418-5811-4778-94b6-8d3ded0d5382" />





- 完成本機單人、3 人同房對戰與 Pinggy 跨網連線實測，牌面、點數、賠率結算與破產 500 救濟皆即時同步。
- 驗證房間列表按 `r` 刷新、非法指令攔截及玩家中途斷線自動推進回合與回收空房，運作穩定無異常。

---

## 未來改進方向
- 終端機 ANSI 彩色牌面顯示
- 回合倒數計時防掛機（逾時自動停牌）
- 結合資料庫記錄戰績排行榜與開發圖形化介面

---

## 參考資料
- Foundations of Python Network Programming
- Python 官方文件（`asyncio` / `socket` / `threading`）
