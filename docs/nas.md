# 裝在 NAS 上（Docker，測試版）

程式在 NAS 上跑，電腦不用開著。電腦、手機用瀏覽器打開就能看。

需要 64 位元的 NAS，而且能裝 Docker：群暉叫 Container Manager，威聯通叫 Container Station。片庫資料要先空出 4 GB，下載完佔 0.7 GB。

**還沒在真的群暉或威聯通上試過**，只在一般的 Linux 和 TrueNAS 的虛擬機上試過。遇到問題請到 GitHub 開 Issue。

**現在只有測試版。** 下面的設定檔裡，`ghcr.io/cyanbog126/the-archive:latest` 最後的 `latest` 要改成 `test`，不然會下載不到。

## 安裝

1. 在 NAS 上建一個資料夾，例如 `docker/the-archive`，裡面再建一個 `data`。
2. 把 [`compose.yaml`](../compose.yaml) 放進 `docker/the-archive`，改三個地方：
   - `user`：你在 NAS 上的帳號編號。用 SSH 登入後打 `id` 就看得到，寫成 `uid:gid`。這個帳號要能讀影片資料夾，也要能寫入 `data`。
   - `SHELF_PASSWORD`：管理密碼，至少 8 個字。寫在引號裡面，引號要留著。不要用 `$`、引號和反斜線，Docker 會把它們當成別的意思，密碼就對不上。
   - 影片資料夾：冒號前面換成你的，例如 `/volume1/影片`。有好幾個就多寫幾行，`/media/` 後面的名字不能一樣：

     ```yaml
     - /volume1/影片:/media/影片:ro
     - /volume2/電影:/media/電影:ro
     ```

     路徑要跟 NAS 上的一模一樣。打錯的話，Docker 可能會自己建一個空的資料夾，程式打得開，但找不到影片。路徑裡有 `$` 的話要寫成 `$$`；有冒號、或空格後面接著 `#` 的，請先改資料夾的名字。
3. 在 Container Manager 新增專案，選這個資料夾，啟動。會用指令的話，在資料夾裡執行 `docker compose up -d`。
4. 用瀏覽器打開 `http://NAS 的 IP 位址:8770`，輸入密碼，照畫面選資料夾、下載資料。
5. 要用手機看，在「設定 → 手機」掃 QR code。

威聯通和 TrueNAS 的做法不一樣，看[威聯通](#威聯通)、[TrueNAS](#truenas)。

打不開的話，先看這個程式的紀錄，最後一行會寫原因。NAS 有開防火牆的話，要放行 8770 和 8771。

## 威聯通

威聯通是把設定貼進 Container Station，不用放檔案。按鈕的名稱照 QNAP 的說明書寫，以 Container Station 3 和 QTS 5 為準。**還沒在真的威聯通上試過**，畫面不一樣的話請告訴我。

### 安裝

1. 在 App Center 安裝 **Container Station**，打開一次。
2. 在 File Station 的 `Container` 裡建一個資料夾 `the-archive`，裡面再建一個 `data`。設定和觀看紀錄會存在這裡。沒有 `Container` 的話，放在別的共用資料夾也可以，下面的路徑要跟著改。**那個共用資料夾要只有你自己能打開**，家人看得到的話，也會看到你的片庫和觀看紀錄。
3. 查帳號的編號，確認路徑，只要做一次：
   - 控制台 → 網路＆檔案服務 → Telnet/SSH，勾 **允許 SSH 連線**，按套用。
   - 在 Windows 打開「終端機」（Mac 也叫終端機），輸入 `ssh 管理員帳號@NAS的IP位址`，再輸入那個帳號的密碼。打密碼時畫面不會動，是正常的。第一次會問要不要繼續，打 `yes`。
   - 出現 Console Management 的話，輸入 `Q`，再輸入 `Y`。
   - 輸入 `id 帳號`，帳號換成你平常看片用的那個。會看到像 `uid=1000(amy) gid=100(everyone)` 的一行，把 1000 和 100 抄下來。不要用 `admin`，它的權限太大。
   - 輸入下面這行，兩個路徑換成你的（引號要留著）。影片的路徑是 `/share/` 加上共用資料夾的名稱，放在 `Multimedia` 裡的 `影片` 就是 `/share/Multimedia/影片`。

     ```
     ls -d "/share/Container/the-archive/data" "/share/影片"
     ```

     兩個路徑都原樣印出來就對了。出現 `No such file or directory` 的是打錯了，大小寫也要一樣，**改到對再往下做**。路徑錯了程式可能還是會開，但設定和觀看紀錄會存到別的地方，NAS 重新開機後可能就不見。
   - 先不要關掉這個視窗，後面可能會用到。
4. Container Station → 應用程式 → **建立**。名稱填 `the-archive`，貼上這段，改四個地方：

   ```yaml
   services:
     the-archive:
       image: ghcr.io/cyanbog126/the-archive:latest
       container_name: the-archive
       user: "1000:100"                               # ① 換成剛才抄的兩個數字
       environment:
         SHELF_PASSWORD: ""                           # ② 管理密碼，寫在引號裡面
         TZ: Asia/Taipei
       volumes:
         - /share/Container/the-archive/data:/data    # ③ 資料夾放在別的地方才要改
         - /share/影片:/media/影片:ro                  # ④ 第一個冒號前面換成影片的路徑
       network_mode: host
       init: true
       restart: unless-stopped
       read_only: true
       tmpfs: ["/tmp:size=64m"]
       cap_drop: [ALL]
       security_opt: [no-new-privileges]
   ```

   - 現在只有測試版，`image` 那一行最後的 `latest` 要改成 `test`。
   - ③ 和 ④ 用第 3 步確認過的路徑。`Z:\` 或 `\\NAS\` 開頭的不能填在這裡。路徑裡有 `$` 的話要寫成 `$$`；有冒號、或空格後面接著 `#` 的，請先改資料夾的名字。
   - 影片放在好幾個地方的話，④ 就多寫幾行，`/media/` 後面的名字不能一樣，例如 `- /share/電影:/media/電影:ro`。
   - 密碼至少 8 個字，不要用 `$`、引號和反斜線。
   - 冒號後面的 `/data` 和 `/media/影片` 不要動。最後的 `:ro` 是唯讀，程式不會改到你的影片。
5. 按 **驗證**，沒有紅字就按 **建立**。第一次要下載，等一下。
6. 用瀏覽器打開 `http://NAS 的 IP 位址:8770`，輸入剛才的密碼，選 `/media/影片`，等它掃描完，就可以接著下載資料。
7. 都好了以後，回到 Telnet/SSH 把 **允許 SSH 連線** 取消。

打不開的話：Container Station → 應用程式，點 `the-archive`，看 **記錄** 分頁，最後一行會寫原因。

- 寫「`data` 不能寫入」：在第 3 步的視窗輸入下面這行，再把應用程式重新啟動。數字和路徑都換成你的，路徑跟第 3 步確認過的一模一樣，引號要留著。它只會改這一個資料夾的擁有者。會再問一次密碼。

  ```
  sudo chown 1000:100 "/share/Container/the-archive/data"
  ```

- 記錄裡沒有錯，但是打不開：NAS 的防火牆要放行 8770 和 8771。

### 頁面寫「沒有權限讀」

第 3 步那個帳號，要能讀放影片的共用資料夾：控制台 → 權限 → 共用資料夾，找到那個資料夾，按 **編輯共用資料夾權限**，看清單裡有沒有**那個帳號自己**，而且是「唯讀」或「讀取/寫入」。只給它所在的群組不算，程式用不到群組的權限。改好後回到程式重新掃描。

這樣還是讀不到，可能是裡面的資料夾另外設過權限（進階資料夾權限）。先不要勾「套用並取代所有現有權限」，它會蓋掉你給別人的設定。請開 Issue 或找我問。

### 以後要改設定

應用程式點 `the-archive`，按「編輯」旁邊的箭頭 → **重新建立**，改完按 **更新**。只按「編輯」改不到這些。

## TrueNAS

TrueNAS 是把設定貼進網頁，不用放檔案。按鈕的名稱以 TrueNAS 25.10 為準。

### 安裝

1. 打開 Apps。右上角寫「Apps Service Not Configured」的話，按 Configuration → **Choose Pool**，選一個儲存池。
2. 打開 Datasets，選儲存池，按 **Add Dataset**。名稱填 `the-archive`，Dataset Preset 選 **Apps**，按 Save。設定和觀看紀錄會存在這裡。
3. 還是在 Datasets，把兩個位置抄下來：點 `the-archive`，看右邊 Details 裡的 **Path**；再點放影片的那個，也看它的 Path。例如寫 `tank/media`，完整的路徑就是 `/mnt/tank/media`。影片在裡面的資料夾也沒關係，會一起找。
4. Apps → Discover Apps → 右上角的 ⋮ → **Install via YAML**。名稱填 `the-archive`，貼上這段，改三個地方，按 Save：

   ```yaml
   services:
     the-archive:
       image: ghcr.io/cyanbog126/the-archive:latest
       user: "568:568"
       environment:
         SHELF_PASSWORD: ""                  # ① 管理密碼，寫在引號裡面
         TZ: Asia/Taipei
       volumes:
         - /mnt/tank/the-archive:/data       # ② 冒號前面換成 the-archive 的路徑
         - /mnt/tank/media:/media/影片:ro    # ③ 第一個冒號前面換成影片的路徑
       network_mode: host
       init: true
       restart: unless-stopped
       read_only: true
       tmpfs: ["/tmp:size=64m"]
       cap_drop: [ALL]
       security_opt: [no-new-privileges]
   ```

   - 密碼至少 8 個字，不要用 `$`、引號和反斜線。
   - `tank` 是範例裡儲存池的名稱，你的可能不一樣。Windows 的網路磁碟機路徑（`Z:\` 或 `\\NAS\`）不能填在這裡。
   - 冒號後面的 `/data` 和 `/media/影片` 不要動。
5. 用瀏覽器打開 `http://NAS 的 IP 位址:8770`，輸入剛才的密碼，選 `/media/影片`，等它掃描完。
6. 有找到影片，就可以接著下載資料。頁面寫「沒有權限讀」的話，看下一段。

打不開的話：Apps 裡點 the-archive，右邊 Workloads 最下面那一列的最後一個圖示是紀錄。點下去再按 **Connect**，最後一行會寫原因。

### 頁面寫「沒有權限讀」

程式用的是 `apps` 這個帳號（編號 568），要讓它可以讀影片。**這會改到影片資料夾的權限，先做快照，改壞了才回得去。**

1. Datasets 裡點放影片的那個，找到 Data Protection，按 **Take Snapshot**，再按 Save。
2. 找到 Permissions，按 **Edit**。
3. 看畫面是哪一種：

**有 Add Item 按鈕（標題是 Edit ACL）**

- 按 **Add Item**。Who 選 **User**，User 選 **apps**，Permissions 選 **Read**。原本列在上面的不要動。
- 按 **Save Access Control List**，回到程式重新掃描。以後放進來的片都讀得到，但原本就在裡面的多半還是不行。
- 原本的也要讀，就要再進來勾 **Apply permissions recursively**。**它會把裡面所有資料夾和檔案的權限，都換成跟這一頁一樣。** 只有你一個人用、裡面沒有另外設過權限，可以放心勾。有幫家人或其他程式分別設定過的，不要勾，會被蓋掉。

**只有 User、Group、Other 的勾選框（標題是 Unix Permissions Editor）**

- 這種沒辦法只開給 `apps`，只能開給 NAS 上的每個帳號。不想這樣，就先不要改。
- 在 Other 那一列勾 Read 和 Execute，按 Save，回到程式重新掃描。原本就在裡面的片還是讀不到的話，再進來勾下面的 **Apply permissions recursively**，再存一次。
- 勾了以後，裡面所有資料夾和檔案的權限，都會換成跟這一頁的勾選一樣，分別設定過的會被蓋掉。以後放進來的片讀不讀得到，要看是怎麼放進去的。讀不到就再做一次。
- 不要為了這個去按 Set ACL 換成另一種權限，原本的分享可能會連不上。

### 以後要改設定

改密碼、換資料夾：Apps 裡點 the-archive，按 **Edit**，改完按 Save 就會生效。再打開時，說明文字和密碼的引號會不見，順序也會變，這是正常的。填新密碼時還是要加引號。

要用「改名」，兩個地方都要改：影片那一行最後的 `:ro` 拿掉；上面 `apps` 的權限從 Read 換成 **Modify**，原本的檔案一樣要套用下去。

## 要知道的事

- **不要用分享器的「連接埠轉送」或反向代理把它放到網際網路上。** 連線沒有加密。在外面要看，用 Tailscale。
- 要用 IP 位址打開，不能用名稱。
- 影片資料夾預設唯讀。要用「改名」，把那一行最後的 `:ro` 拿掉，再重新建立，`user` 的帳號也要能修改那些檔案。少數硬碟（例如掛載進來的網路資料夾）沒辦法保證不蓋掉同名的檔案，程式就不會改，會寫出來。
- 設定檔改了以後（密碼也是），要在 Docker 裡**重新建立**專案才會生效，只按重新啟動沒有用。用指令的話是 `docker compose up -d`。威聯通是「重新建立」，TrueNAS 是按 Edit，再按 Save。
- 30 天沒打開的瀏覽器要重新輸入密碼。改掉密碼，所有瀏覽器都要重新登入。
- 用管理密碼登入的瀏覽器會把影片旁邊的封面圖留 30 天，下次打開比較快。登出不會刪掉這些圖，所以不要在別人的電腦上登入。用 QR code 連的手機不會留。
- 瀏覽器會把登入用的 Cookie 也送給同一個 IP 位址上的其他網頁服務。拿到它的人改不了設定，也動不了檔案，但看得到片庫和資料夾的位置。NAS 上不要裝來路不明的服務。
- 瀏覽器只能播 MP4。MKV 要在「設定 → 手機」下載播放元件。裝好後手機和 Safari 可以播，電腦的其他瀏覽器要看它支不支援；不支援的會寫「瀏覽器播不了」。AVI、WMV 播不了。
- 設定、評分、看到哪裡都在 `data`，備份它就好。裡面有 OpenList 的令牌，沒有加密，不要傳給別人。

## 換新版

在 Container Manager 停止專案，重新下載映像檔，再重新建立。或是執行：

```
docker compose pull
docker compose up -d
```

威聯通：Container Station → 映像檔，在 `the-archive` 那一列的「動作」選 **取出**，下載完再到應用程式按「編輯」旁邊的箭頭 → **重新建立** → **更新**。（還沒試過。）

TrueNAS：Apps 的清單有 Updates 一欄，寫有新版時，點 the-archive，按 ⋮ → **Update**。（映像檔還沒公開，這一步還沒試過。）

設定和觀看紀錄都在 `data`，換版不會不見。
