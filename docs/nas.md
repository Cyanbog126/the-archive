# 裝在 NAS 上（Docker，測試版）

程式在 NAS 上跑，電腦不用開著。電腦、手機用瀏覽器打開就能看。

需要 64 位元的 NAS，而且能裝 Docker：群暉叫 Container Manager，威聯通叫 Container Station。片庫資料要先空出 4 GB，下載完佔 0.7 GB。

**還沒在真的群暉或威聯通上試過**，只在一般的 Linux 上試過。遇到問題請到 GitHub 開 Issue。

## 安裝

1. 在 NAS 上建一個資料夾，例如 `docker/the-archive`，裡面再建一個 `data`。
2. 把 [`compose.yaml`](../compose.yaml) 放進 `docker/the-archive`，改三個地方：
   - `user`：你在 NAS 上的帳號編號。用 SSH 登入後打 `id` 就看得到，寫成 `uid:gid`。這個帳號要能讀影片資料夾，也要能寫入 `data`。
   - `SHELF_PASSWORD`：管理密碼，至少 8 個字。不要用 `$`、引號和反斜線，Docker 會把它們當成別的意思，密碼就對不上。
   - 影片資料夾：冒號前面換成你的，例如 `/volume1/影片`（群暉）、`/share/影片`（威聯通）、`/mnt/pool/影片`（TrueNAS）。有好幾個就多寫幾行，`/media/` 後面的名字不能一樣：

     ```yaml
     - /volume1/影片:/media/影片:ro
     - /volume2/電影:/media/電影:ro
     ```
3. 在 Container Manager（或 Container Station）新增專案，選這個資料夾，啟動。會用指令的話，在資料夾裡執行 `docker compose up -d`。
4. 用瀏覽器打開 `http://NAS 的 IP 位址:8770`，輸入密碼，照畫面選資料夾、下載資料。
5. 要用手機看，在「設定 → 手機」掃 QR code。

打不開的話，先看這個程式的紀錄，最後一行會寫原因。NAS 有開防火牆的話，要放行 8770 和 8771。

## 要知道的事

- **不要用分享器的「連接埠轉送」或反向代理把它放到網際網路上。** 連線沒有加密。在外面要看，用 Tailscale。
- 要用 IP 位址打開，不能用名稱。
- 影片資料夾預設唯讀。要用「改名」，把那一行最後的 `:ro` 拿掉，再重新建立。
- 設定檔改了以後（密碼也是），要在 Docker 裡**重新建立**專案才會生效，只按重新啟動沒有用。用指令的話是 `docker compose up -d`。
- 30 天沒打開的瀏覽器要重新輸入密碼。改掉密碼，所有瀏覽器都要重新登入。
- 瀏覽器會把登入用的 Cookie 也送給同一個 IP 位址上的其他網頁服務。拿到它的人改不了設定，也動不了檔案，但看得到片庫。NAS 上不要裝來路不明的服務。
- 瀏覽器只能播 MP4。MKV 要在「設定 → 手機」下載播放元件。裝好後手機和 Safari 可以播，電腦的其他瀏覽器要看它支不支援；不支援的會寫「瀏覽器播不了」。AVI、WMV 播不了。
- 設定、評分、看到哪裡都在 `data`，備份它就好。裡面有 OpenList 的令牌，沒有加密，不要傳給別人。

## 換新版

在 Container Manager 停止專案，重新下載映像檔，再重新建立。或是執行：

```
docker compose pull
docker compose up -d
```
