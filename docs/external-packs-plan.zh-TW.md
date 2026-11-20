# 外部模型包實作計畫（階段一＋階段二＋`tak://` 下載）

狀態：V1 至 V8 已驗證，S1、S2 已實作（未 commit）。計畫寫成時的基準是 commit `3b66eb8`（目錄 v11，55 個模型）；目前是 `7431e8b`（目錄 v13，56 個模型）。使用者已做的決定與仍待確認的事項彙整在第 8 節。

目標：套件的 APK 固定不變，新增或更新模型改由「模型包」匯入。使用者可以把模型包放進資料夾、從 Import Manager 或資料包匯入，或點一個 `tak://` 網址讓 ATAK 下載後匯入。

文中的依據標記：

- **[原始碼]**：ATAK-CIV 5.5.1.10 原始碼（commit `9f6893d`）的明確行為。
- **[5.7 SDK]**：在 `ATAK-CIV-5.7.0.15-SDK/main.jar` 的類別檔內找到相同的字串或類別。只代表功能還在，不代表行為逐行相同。
- **[實測]**：本專案在模擬機上跑過。
- **[未驗證]**：推論，列在第 7 節，並在第 6 節安排小型驗證。

## 1. ATAK 對 `tak://` 的實際支援

### 1.1 進入點

| 項目 | 內容 | 依據 |
|---|---|---|
| 誰接收 | `ATAKActivity` 的 intent filter 接受 `VIEW`＋`BROWSABLE`、scheme 為 `tak` 的任何網址，沒有限制 host | [原始碼] `AndroidManifest.xml` |
| 如何分派 | `ATAKActivity` 把網址放進區域廣播 `com.atakmap.app.ONSTART_URI`（extra `uri`），由各元件自行判斷 host 與 path | [原始碼]；[5.7 SDK] 有同一個常數 |
| 內建動作 | 只有三個：`com.atakmap.app/enroll`、`com.atakmap.app/import`、`com.atakmap.app/preference` | [原始碼]；[5.7 SDK] 全部類別檔中只找到這三個 |
| 套件能否自訂 | 可以註冊同一個區域廣播，處理自己的 host（例如 `tak://com.atakmap.android.twvehicles/...`）。內建三個接收器只認自己的 host＋path，不會誤觸 | [原始碼] 機制如此；套件實際註冊 [未驗證] |

### 1.2 內建的匯入動作

網址格式（`url` 參數要做 URL 編碼）：

```
tak://com.atakmap.app/import?url=https%3A%2F%2Fexample.com%2Fpacks%2Ftw-vehicles-12.twvm
```

| 項目 | 行為 | 依據 |
|---|---|---|
| 使用者確認 | 跳出對話框顯示完整下載網址（標題 Import，按鈕 No／Yes，不可取消），按「是」才下載；按「否」完全不下載 | [原始碼]；[實測] V1 |
| 通訊協定 | 明文 `http` 可用。`https` 走 ATAK 的 `CentralTrustManager`，自簽憑證會交握失敗，使用者只看到通知「Remote File Download Failed」，沒有信任憑證的選項；伺服器須使用系統或 ATAK 信任的 CA 憑證 | [實測] V1、V2 |
| 主機限制 | 沒有允許清單，任何主機都可以 | [原始碼] |
| 大小限制 | 沒有。整個回應直接寫入檔案 | [原始碼] `ImportFileDownloader` |
| TAK Server | 下載主機等於已連線的 TAK Server 且為 `https`、連接埠 8443 時，使用該連線的用戶端憑證 | [原始碼] |
| 其他主機 | 一般 `URLConnection`，支援 ATAK 的 HTTP 驗證處理 | [原始碼] |
| 落地位置 | `atak/tmp/`，檔名取網址路徑的最後一段。5.7 與原始碼不同：檔名已有副檔名時不會因 Content-Type 而改變（`test.twvm` 以 `application/zip` 提供仍是 `test.twvm`）；沒有副檔名時才依 Content-Type 補上（`pack`＋`application/zip` → `pack.zip`）。`atak/tmp/` 由 ATAK 在啟動與退出時清空，匯入結束時不會刪除 | [實測] V2、V8 |
| 下載後 | 交給 `ImportFileTask`，所有符合的匯入處理器都會收集起來（多個時可能讓使用者選），再依序呼叫 `beginImport()`，第一個回傳 true 的生效。依副檔名的內建處理器先比對，套件處理器排在其後、在 Layers 與「純 zip 當資料包」的備援處理器之前 | [實測] V3 |
| 套件註冊 | 繼承 `gov.tak.api.importfiles.ImportResolver`，在 `onStart()` 以 `ImportExportMapComponent.getInstance().addImporterClass(resolver)` 註冊，`onStop()` 以 `removeImporterClass(resolver)` 移除。升級或解除安裝套件時會正常移除 | [實測] V3 |
| 資料包 | 由內建資料包處理器解開，套件處理器收到的是解開後的檔案（`datapackage/files/<uid>/…/*.twvm`，旗標 `IMPORT_COPY`）。ATAK 會把套件 `getDestinationPath()` 回傳的路徑記為這份資料包的內容位置 | [實測] V5 |

結論：**不需要套件自己下載**。套件只要註冊一個匯入處理器，認得模型包，內建的 `tak://com.atakmap.app/import`、Import Manager 與資料包三條路都會把檔案交給它。

注意：舊的 `com.atakmap.android.importfiles.sort.ImportResolver` 已標記在 5.8 移除，要用 `gov.tak.api.importfiles.ImportResolver`。[原始碼]

### 1.3 內建動作做不到的事

內建匯入沒有主機允許清單、沒有大小上限、不強制 HTTPS，匯入處理器也拿不到原始網址。所以完整性檢查必須放在模型包本身（第 4 節），不能依賴傳輸過程。模型包不簽章（4.1 節），因此套件無法驗證來源。

**已決定：下載完全交給 ATAK 內建機制，套件只註冊認得模型包的匯入處理器。** 套件不自行下載，也不註冊自訂的 `tak://` 動作（原本的選配項目 S8 不做）。因此要接受下列限制：

- 任何人都能做出指向任意主機的 `tak://` 匯入連結，ATAK 只會顯示網址請使用者確認。
- 檔案會先完整下載到 `atak/tmp/`，套件在那之後才有機會檢查大小與內容。
- 套件無法強制 HTTPS，也無法得知檔案是從哪個網址來的。

## 2. 模型包格式

一個 ZIP 檔，副檔名 `.twvm`（避免被內建的 `.zip` 處理器當成資料包或其他格式）。

```
pack.json              包層級資訊
catalog.json           與現行 APK 內的格式相同
<目錄>/<模型id>.zip    每個模型一個 ZIP：一個大寫 .DAE＋一張 PNG，規格不變
```

`pack.json`：

```json
{
  "schema": 1,
  "id": "tw-vehicles",
  "version": 12,
  "min_plugin": "0.2.0",
  "title": "臺灣車輛模型",
  "catalog_sha256": "<catalog.json 的 SHA-256>"
}
```

`catalog.json` 已經列出每個模型 ZIP 的 SHA-256，`pack.json` 再記錄 `catalog.json` 的 SHA-256，形成一條雜湊鏈。這只能確認包在傳遞或解開時沒有損壞或缺檔；做包的人可以同時改內容與雜湊，所以它不能防竄改，也不能說明包是誰做的。

裝置上的位置：

| 路徑 | 用途 |
|---|---|
| `atak/tools/tw_vehicle_models/import/` | 階段一的投遞資料夾：放進 `.twvm`，套件啟動時處理後刪除或移到 `rejected/` |
| `atak/tools/tw_vehicle_models/packs/<包id>/` | 已安裝的包：解開後的 `pack.json`、`catalog.json` 與模型 ZIP |
| `atak/tools/tw_vehicle_models/packs/state.json` | 各包的版本、安裝順序與取代記錄（3.1 節） |
| `atak/tools/tw_vehicle_models/<目錄>/` | APK 內建目錄（包 id 視為 `builtin`），維持現狀 |

## 3. 匯入、新增與更新的規則

所有入口（資料夾、Import Manager、資料包、`tak://`）最後都走同一個流程 `installPack(File twvm)`，內部分成 `preparePack()` 與使用者確認後的 `commitPack()`（4.1 節）。

1. **驗證**（第 4 節）。任何一項失敗就整包拒絕，不解開、不註冊、不動既有的包，並通知使用者原因。
2. **版本比較**：同一個包 id，只有版本較高才安裝；相同或較低就拒絕並記錄。
   **摘要確認**：顯示將新增、更新與取代的模型，使用者按「安裝」才繼續，取消就停在這裡（4.1 節）。
3. **解開**到暫存資料夾，全部成功後才換掉 `packs/<包id>/`。
4. **註冊**：先移除這個包原本註冊的模型，再依新的 `catalog.json` 註冊。沿用現有的雜湊比對：ZIP 有變才換、只刪那個模型的縮圖。
5. **名稱衝突**：外部包可以強制取代同名模型，見 3.1。
6. **改名與停用類別**：與現在相同，靠 `aliases` 與 `retired_categories`。

啟動順序：套件 `onStart()` 先註冊 `builtin`，再依「安裝順序」註冊 `packs/` 內的每一包，最後處理 `import/`。安裝順序記錄在 `packs/state.json`，不能用包 id 的字母順序代替，否則重啟後生效的模型可能與匯入當時不同。

### 3.1 名稱衝突：外部包強制取代

**已決定：外部包可以強制取代。** 「類別／名稱」相同的模型，後安裝的包生效。

| 項目 | 規則 |
|---|---|
| 如何表達「強制」 | 不需要在包內另外宣告。只要外部包含有與現有模型相同的「類別／名稱」，安裝時就取代。這樣舊格式的包也適用，使用者不必理解額外的旗標 |
| 誰生效 | 後安裝者。`builtin` 永遠視為最早安裝。同一個包升級版本時保留它原本的順序位置，不會因為升級而蓋過比它晚安裝的包 |
| 取代的單位 | 單一模型。被取代的包的其他模型照常註冊 |
| 註冊動作 | 對被取代的模型呼叫 `removeVehicle()`，再以新包的檔案 `addVehicle()`。同一個「類別／名稱」任何時候只有一筆註冊 |
| 縮圖失效 | 縮圖路徑是 `.iconcache/<類別>/<zip 主檔名>.png`。被取代模型的縮圖一律刪除；新模型的檔名若相同也刪除，讓 ATAK 重算 |
| 既有地圖項目 | 只記「類別／名稱」，但執行中的項目各自持有一份模型資訊，不會自動換（V6）。套件在註冊變動後，掃描地圖上的項目，對受影響的「類別／名稱」呼叫 `VehicleModel.setVehicleInfo()`，立即換成新模型 |
| 告知使用者 | 安裝完成的通知列出被取代的模型數與名稱（過多時只列前幾個與總數） |
| 記錄 | `packs/state.json` 記錄每個包的 id、版本、安裝順序與安裝時間，以及每一筆取代：類別／名稱、被取代的包 id 與版本、取代者的包 id 與版本。log 每筆寫一行 `Override <類別/名稱>: <舊包>@<版本> -> <新包>@<版本>` |
| 回復 | 移除取代者的那一包（S9 的畫面提供「移除」，或刪除 `packs/<包id>/` 後重新載入套件）。套件重新依安裝順序註冊，被取代的模型自動還原：內建模型在 APK 內，其他外部包仍在 `packs/`。地圖上的既有項目同樣要由套件主動更新；只重新載入套件時，它們會停在被取代的版本，直到 ATAK 重啟（V6） |

**已決定：外部包之間也可以互相取代，後安裝者生效**（上表）。當時比較的兩種做法如下，保留作為紀錄：

| | 外部包之間也可取代（採用） | 外部包只能取代內建模型 |
|---|---|---|
| 行為 | 後安裝者生效，一律成功 | 與另一個外部包同名時，後到的那一包整包拒絕 |
| 優點 | 規則單一；任何單位都能發布修正包 | 不會有兩個來源互相蓋掉而使用者沒注意到 |
| 缺點 | 各裝置的安裝順序不同時，同一個名稱會顯示不同的模型，而且兩邊都不會出錯 | 要改用另一個來源的模型時，必須先移除舊包 |
| 實作 | 需要安裝順序與取代記錄 | 較簡單，不需要順序 |

## 4. 完整性檢查

| 檢查 | 內容 |
|---|---|
| 大小上限 | 模型包 50 MB、單一模型 ZIP 700 KB（現行建置上限）、檔案數 500、解開後總量 200 MB |
| ZIP 路徑 | 拒絕含 `..`、絕對路徑、反斜線或符號連結的項目；只接受第 2 節列出的結構 |
| 雜湊鏈 | `catalog.json` 的 SHA-256 等於 `pack.json` 的 `catalog_sha256`；每個模型 ZIP 的 SHA-256 等於 `catalog.json` 的記錄。只防損壞與缺檔，不防竄改（第 2 節） |
| 模型規格 | 每個模型 ZIP 恰好一個大寫 `.DAE` 與一張 PNG，都在根目錄。ATAK 會刪掉它載入失敗的模型檔，所以要在註冊前擋下 |
| 名稱 | 類別與名稱不含路徑字元，長度有上限；`min_plugin` 不高於目前套件版本 |

上表的檢查全部都做，任何一項失敗就整包拒絕，不做部分套用（第 3 節步驟 1）。大小上限是在檔案下載完成後才檢查（1.3 節）。模型包不簽章，見 4.1 節。

### 4.1 模型包簽章：不簽章（已決定）

**已決定：模型包本身不需要簽章**（原本列出的選項 A）。套件不驗證模型包的來源，不需要 `pack.sig`、簽章工具、內建在 APK 的公鑰，也沒有私鑰要保管。原本為簽章列出的選項 B（內建公鑰）與 C（裝置上核准金鑰）不做。

APK 的簽章不受影響：正式版 APK 仍走 TPP（5.1 節），那確保的是套件程式經 TPP 建置，與模型包是誰做的無關。

**這個決定的後果。** 三項已決定的事加在一起：

- 下載交給 ATAK 內建機制，沒有主機限制（1.3 節）；
- 外部包可以強制取代同名模型（3.1 節）；
- 模型包不簽章。

結果是：任何人做的模型包，只要使用者在 ATAK 的確認對話框按下同意（或從 Import Manager、資料包匯入），就能新增車輛模型，或取代既有車輛的外觀。套件只能確認包的結構正確、沒有損壞，無法分辨它來自可信的發布者還是別人。由於 CoT 只記「類別／名稱」，被取代後，地圖上既有項目與其他裝置傳來的項目都會以新的外觀顯示。另外，模型是資料不是程式，但 ATAK 會以模型載入器解析這些檔案；第 4 節的檢查只限制結構與大小，不檢查 `.DAE` 的內容。

**不靠簽章仍可做的緩解：**

| 緩解 | 狀態 | 內容 |
|---|---|---|
| ATAK 的下載確認 | 既有（ATAK 內建） | `tak://` 匯入時顯示完整網址，按「是」才下載（1.2 節）。使用者看得到主機，但套件不能加上限制 |
| 安裝完成的通知 | 既有設計（3.1 節） | 通知列出被取代的模型數與名稱，過多時只列前幾個與總數 |
| 取代記錄 | 既有設計（3.1 節） | `packs/state.json` 與 log 的 `Override` 行記錄每一筆取代：哪個模型、被哪一包的哪個版本取代 |
| 單鍵移除回復 | 既有設計（3.1 節、S9） | 在已安裝的包一覽中移除取代者那一包，被取代的模型自動還原 |
| 匯入前的摘要確認 | 已決定，列入必做（S5） | 驗證通過後、套用前，先顯示包 id、版本、將新增的模型與「將被取代」的模型（與被取代者的包 id 和版本），由使用者按「安裝」才套用，按「取消」就不動任何東西。見下方說明 |
| 只允許取代內建模型 | 不採用（3.1 節：外部包之間也可取代） | 原本可減少「兩個來源互相蓋掉而沒人注意」的情況；改由摘要確認列出被取代模型所屬的包與版本，以及取代記錄來補足 |

實際的防線主要在發布管道：使用者只匯入來自已知來源的連結或資料包。

**匯入前的摘要確認（已決定）。** `installPack()` 拆成兩步：

1. `preparePack(File)`：把檔案複製到 `packs/.staging/`，做完第 4 節的檢查與版本比較，算出摘要（新增、更新、取代、移除的模型清單）。不註冊、不動 `packs/`。
2. `commitPack(staged)`：使用者確認後才執行第 3 節的步驟 3 以後（解開、註冊、取代、寫 `state.json`）。取消時刪掉暫存檔。

| 入口 | 確認方式 |
|---|---|
| Import Manager、資料包、`tak://` | 匯入處理器的 `beginImport()` 只做 `preparePack()` 後立即返回，再在 UI 執行緒顯示摘要對話框；不在 `beginImport()` 內等待使用者。檔案先複製到 `packs/.staging/<每次不同的名稱>.twvm`：`atak/tmp/` 會在 ATAK 重啟時清空，資料包內容與 Import Manager 選的使用者檔案也不屬於套件。套件不刪除、不搬移來源檔 [實測，V8] |
| 階段一的 `import/` 資料夾 | 放檔的是管理者或 MDM，套件啟動時同樣顯示摘要對話框，使用者確認後才安裝。地圖畫面還沒準備好時，延後到可顯示對話框再問 |

摘要中有「將被取代」的模型時，對話框以醒目方式列出，並標明取代後可在已安裝的包一覽（S9）移除回復。驗證失敗或版本不高於已安裝版本的包不會走到確認這一步，直接通知拒絕原因。

## 5. 由誰提供下載

| 來源 | 網址形式 | 說明 |
|---|---|---|
| 一般 HTTPS 伺服器 | `https://example.com/packs/tw-vehicles-12.twvm` | 最單純。路徑最後一段就是檔名，副檔名保留。回應的 Content-Type 建議用 `application/octet-stream`，避免 ATAK 在檔名後面加上 `.zip` |
| TAK Server 檔案 | `https://<server>:8443/Marti/sync/content?hash=<sha256>` | 已連線時會用用戶端憑證。路徑最後一段是 `content`，沒有副檔名，匯入處理器必須能靠內容辨認。靠內容辨認在 V3 已確認可行，但未在真的 TAK Server 上測過 [未驗證] |
| TAK Server 資料包 | 把 `.twvm` 放進資料包，由伺服器或聯絡人傳送 | 不需要 `tak://`。解開後交給套件處理器 [實測，V5；以 `tak://` 匯入資料包測試，未經 TAK Server 傳送] |

`tak://` 連結可以放在網頁、訊息或 QR code。ATAK 沒有執行時，點連結會先啟動 ATAK，等套件載入並註冊好匯入處理器後才處理網址 [實測，V4]。使用 HTTPS 時，伺服器必須用系統或 ATAK 信任的憑證；自簽憑證會下載失敗 [實測，V2]。

三種來源都由 ATAK 內建機制處理，套件不區分，也不需要為個別來源寫程式。

### 5.1 正式版 APK：tak.gov TPP 簽章流程

**已決定：正式版走 tak.gov 的 TPP（第三方套件簽章流程）。**

| 項目 | 內容 | 依據 |
|---|---|---|
| TPP 是什麼 | TAK.gov 提供的臨時建置服務，替第三方套件簽章。不在美國拒絕往來名單上的人都可以使用；提交的內容不受監看，政府也不保存。以這種方式簽章的套件，ATAK 會向使用者顯示「由第三方簽章服務簽章」的標示 | [官方] <https://tak.gov/pages/our-process> |
| ATAK 如何檢查套件簽章 | 套件的簽章要等於 ATAK 本身的簽章、在 ATAK 內建的可接受金鑰清單內，或通過 app transparency 簽章檢查；ATAK 是 `sdk` 建置類型時略過檢查 | [原始碼] `AtakPluginRegistry.verifySignature()` |
| 偵錯版 | 以本機偵錯金鑰簽章，只能在開發版（SDK）ATAK 載入。本專案到目前為止的驗收都是這種組合 | [實測] |
| 正式版 | 要在一般發行的 ATAK-CIV 上載入，必須由 TPP 建置並簽章 | [原始碼] 推得；本專案尚未送過 TPP |
| 提交方式 | 把原始碼打包上傳，由 TPP 建置後下載已簽章的 APK；每個 ATAK 版本各提交一次，失敗時可以看建置紀錄 | 社群專案的說明，[未驗證]。官方的提交規則在 tak.gov 登入後的頁面，本計畫沒有查到 |

對本專案建置與發布的影響：

- **提交的是原始碼，不是 APK。** 簽章金鑰在 TPP 手上，本機無法產生正式版。
- **原始碼包必須自給自足。** TPP 的建置環境不會有 Blender 與 Python，所以 `app/src/main/assets/tw_vehicle_models/` 內的模型 ZIP 要以實際檔案放進原始碼包，不能是 Git LFS 的指標檔。目前 Gradle 建置只打包現成的 assets，不會執行模型產生流程，這一點已符合。TPP 建置時能否連網下載相依套件、對原始碼包的結構與大小有什麼限制，[未驗證]。
- **機密不能進原始碼包。** `local.properties` 與任何私鑰都要排除。
- **版本對應。** 套件宣告 API `5.6.0`、以 5.7 SDK 編譯。TPP 是否依提交時選的 ATAK 版本各建一份、一份 APK 能否跨版本使用，[未驗證]。
- **偵錯版換成正式版要先解除安裝。** 兩者簽章金鑰不同，Android 不允許直接覆蓋安裝。解除安裝不會刪除 `atak/tools/tw_vehicle_models/`，已安裝的模型包會保留。
- **每次改套件程式都要重新送 TPP。** 這正是把模型改成模型包的理由：新增或更新模型不必再送一次。反過來說，模型包的格式與驗證規則（`schema`、`min_plugin`）要在第一個正式版就定好，之後才不必為了格式而重送。

## 6. 工作項目

驗收都在模擬機 `emulator-5554` 上進行，每次檢查 crash 緩衝區、ANR 與低記憶體事件，期間主機不跑 Blender 或 Gradle。另一個工作階段正在用同一台模擬機時，先等它結束；V1 到 V4 會跳出對話框並切換畫面，不能與它同時進行。

### 先做的小型驗證（排除未知數，不改套件的正式程式）

| 編號 | 要確認的事 | 做法 | 通過條件 |
|---|---|---|---|
| V1 | 5.7 的 `tak://` 匯入流程與原始碼一致 | 在主機開一個靜態檔案伺服器，放一個小的 KML。執行 `adb -s emulator-5554 shell am start -a android.intent.action.VIEW -d "tak://com.atakmap.app/import?url=<編碼後的網址>"` | 出現確認對話框；按「是」後檔案出現在 `atak/tmp/` 並被匯入 |
| V2 | 明文 HTTP 在 5.7 是否可用 | V1 分別用 `http://10.0.2.2:<port>/` 與 HTTPS 各做一次 | 記錄兩者結果，決定文件要不要寫「必須 HTTPS」 |
| V3 | 套件註冊的匯入處理器會收到下載的檔案，檔名與副檔名如何變化 | 用一個只寫 log 的測試套件（或在分支上暫加）註冊 `gov.tak.api.importfiles.ImportResolver`，副檔名 `.twvm`；用 V1 的方式下載 `test.twvm`，Content-Type 分別設為 `application/octet-stream` 與 `application/zip` | log 顯示 `match()` 與 `beginImport()` 被呼叫，並記下收到的檔名；沒有被內建處理器搶先接走 |
| V4 | ATAK 未執行時點連結 | 強制停止 ATAK 後執行 V3 的指令 | ATAK 啟動後仍跳出確認並完成匯入；若沒有，記錄現象 |
| V5 | 資料包內的 `.twvm` | 把 `test.twvm` 包進資料包，用 Import Manager 匯入 | 測試處理器收到檔案 |
| V6 | 執行中重新註冊 | 在分支上對一個已放在地圖上的模型呼叫 `removeVehicle()` 再 `addVehicle()` 換成不同的 ZIP | 記錄地圖上的模型與面板縮圖是否不必重啟就更新 |
| V7 | 既有模型被替換時單一縮圖重算 | 把一個模型的 ZIP 換成內容不同的版本後重新載入套件 | 只有那個縮圖被刪除並重算，其他類別的縮圖數量不變 |
| V8 | 匯入處理器先返回、之後再顯示對話框是否可行 | 在 V3 的測試處理器中，`beginImport()` 把檔案複製到私有資料夾後立即回報成功，再從 UI 執行緒顯示對話框 | 對話框正常顯示；記錄 ATAK 是否在匯入結束後刪除 `atak/tmp/` 的原檔，以及回報成功對 Import Manager 畫面的影響 |

V1 到 V5、V8 決定階段二的做法；V6、V7 決定「更新後要不要提示重啟」。

### 驗證結果（2026-11-19，ATAK-CIV 5.7.0.15，emulator-5554）

V3 至 V8 用的測試程式在分支 `spike/import-resolver`（worktree `atak-tw-vehicle-models-spike`，未 commit），不在 `master`。過程中沒有 crash、ANR 或低記憶體事件。

| 編號 | 結果 | 對計畫的影響 |
|---|---|---|
| V1 | 通過。確認對話框（No／Yes，不可取消）→ 下載到 `atak/tmp/v1-test.kml` → `ImportFileTask` 匯入，KML 出現在 Overlay Manager。按「否」完全不下載 | 1.2 節維持 |
| V2 | 明文 HTTP 可用。自簽 HTTPS 交握失敗，只有一則「Remote File Download Failed」通知。網址檔名已有副檔名時不受 Content-Type 影響；沒有副檔名才補 | 1.2 節已改；文件要寫明 HTTPS 須用受信任的憑證 |
| V3 | 通過。`test.twvm`（`application/octet-stream` 或 `application/zip`）與無副檔名的 `/pack`（落地為 `pack.zip`）都只有套件處理器符合；後者靠內容（ZIP 根目錄有 `pack.json`）辨認，資料包備援處理器主動讓出 | `match()` 同時看副檔名與內容 |
| V4 | 通過。ATAK 冷啟動時會等套件載入、處理器註冊完成後才處理待處理的網址 | 不需要延後處理 |
| V5 | 通過。資料包內的 `.twvm` 解開後交給套件處理器（`IMPORT_COPY`）。ATAK 把 `getDestinationPath()` 回傳的路徑記為資料包內容 | `getDestinationPath()` 要回傳每次不同的暫存路徑，安裝或取消後刪除 |
| V8 | 通過。`beginImport()` 複製檔案後立即回傳 true，再送到 UI 執行緒顯示對話框，各條路都正常。ATAK 不會在匯入後刪除原檔，`atak/tmp/` 在 ATAK 重啟時清空。即使旗標是 `IMPORT_MOVE`，ATAK 也不會替處理器搬移來源檔。處理器只回傳 true 時，ATAK 不顯示任何成功訊息 | 套件自行發通知（或呼叫 `onFileSorted`／`notifyImportListeners`）；不刪除使用者自己選的來源檔 |
| V6 | 只在 `VehicleModelCache` 執行 `removeVehicle()`／`addVehicle()`，已放在地圖上的項目不會換（平移、縮放都不會），因為每個項目自己持有一份 `VehicleModelInfo`。對受影響項目呼叫 `VehicleModel.setVehicleInfo(新 info)` 後立即換成新模型。重啟 ATAK、或收到同一 uid 的新 CoT 也會換。執行中重新載入套件後，所有既有項目仍指向舊的 info | S6 由套件主動更新地圖項目，不需要「重啟才生效」的提示；3.1 節的回復也要做同樣的更新 |
| V7 | 通過。內容改變的模型只刪除它自己的縮圖，開啟面板時重算；其他縮圖的時間與雜湊都不變。執行中重新載入與重啟 ATAK 結果相同。改用不同主檔名的 ZIP 時，ATAK 產生新縮圖，舊的變成孤兒，下次啟動由現有清理機制刪除 | 現有的單一縮圖失效做法正確 |

### 階段一：資料夾掃描

| 步驟 | 內容 | 要改的檔案 | 驗收 |
|---|---|---|---|
| S1 | 模型包建置：`tools/make_pack.py OUT.twvm` 從已建好的 assets 輸出 `pack.json`、`catalog.json`、模型 ZIP（不放進 `build_models.py`，以免誤觸 Blender 重建）；`tools/verify_pack.py` 實作第 4 節的檢查，作為 Java 版的參考。不簽章（4.1 節）。**已完成（未 commit）** | `tools/make_pack.py`（新）、`tools/verify_pack.py`（新）、`README.md` | 主機上解開檢查結構與雜湊；同樣輸入重建，內容相同 |
| S2 | 套件重構：把「讀目錄、解壓、註冊、清理」抽成與來源無關的類別（`PackRegistry`＋`ModelSource`，內建目錄為 `AssetModelSource`），`builtin` 走同一條路。行為不變；縮圖清理改依所有來源目錄的聯集，讓 S3 的外部包與內建共用類別。**已實作（未 commit）** | `TwVehicleModelsPlugin.java`、`PackRegistry.java`、`ModelSource.java`、`AssetModelSource.java`（新） | `acceptance.py --incremental` 全過；log 仍是「Registered 56 vehicle models and 3 aliases (catalog v13)」 |
| S3 | `PackInstaller`：第 3、4 節的驗證、版本比較、解開、強制取代（3.1 節）與 `state.json`；啟動時處理 `import/` 與 `packs/` | `PackInstaller.java`（新，`preparePack()`／`commitPack()`）、`PackVerifier.java`（新）、`PackConfirmDialog.java`（新，摘要確認）、`TwVehicleModelsPlugin.java` | 以 `adb push` 放入一個含 1 個新模型的包，重新載入套件：出現摘要確認，按「取消」後什麼都沒變、暫存檔已刪；再載入一次按「安裝」：模型出現、縮圖產生、以 CoT 放置成功。再放入版本較低的包、雜湊錯誤的包、含 `../` 路徑的包、超過大小的包：全部被拒絕，既有模型不受影響。另放入一個與內建模型同名的包：摘要確認列出「將被取代」的模型，確認後該模型被取代、縮圖重算、log 有 `Override` 行；重啟後仍是新模型；移除該包後恢復內建模型 |
| S4 | 驗收腳本支援模型包：`acceptance.py --pack FILE` 推送後檢查；基準檔依包 id 區分 | `tools/acceptance.py`、`tools/send_test_cot.py` | 腳本對 S3 的情境全過 |

### 階段二：Import Manager、資料包與 `tak://`

| 步驟 | 內容 | 要改的檔案 | 驗收 |
|---|---|---|---|
| S5 | 註冊匯入處理器：`match()` 認 `.twvm` 副檔名或 ZIP 根目錄有 `pack.json`（V3）；`getDestinationPath()` 回傳每次不同的暫存路徑；`beginImport()` 複製到暫存、呼叫 `preparePack()` 後立即回傳 true，再在 UI 執行緒顯示摘要確認（V8），確認後 `commitPack()`，取消或完成後刪除暫存檔；不動來源檔。成功或失敗都由套件發通知 | `PackImportResolver.java`（新）、`TwVehicleModelsPlugin.java` | 用 Import Manager 選取裝置上的 `.twvm`：出現摘要確認，取消不安裝、確認後安裝成功；壞包不出現確認，直接被拒絕並看到原因。另測：無副檔名網址、資料包內的包、ATAK 未執行時點 `tak://`、重複匯入同一個包、Import Manager 以 HTTP 網址匯入、從 Data Packages 畫面刪除資料包 |
| S6 | 執行中重新註冊：安裝、移除或套件重新載入後，`removeVehicle()`／`addVehicle()`，再掃描 `MapView.getRootGroup()` 的項目，對本套件受影響的「類別／名稱」呼叫 `VehicleModel.setVehicleInfo(cache 中的新 info)`。不需要「重啟才生效」的提示（V6） | `PackRegistry.java` | 匯入後不重啟 ATAK：新模型出現在面板，地圖上已放置的同名項目立即換成新外觀；移除該包後立即恢復；套件在 ATAK 執行中重新安裝後，既有項目指向目前註冊的模型 |
| S7 | `tak://` 下載：不寫下載程式，使用內建的 `tak://com.atakmap.app/import?url=`。提供產生連結與 QR code 的工具，並寫明伺服器的 Content-Type 要求 | `tools/make_link.py`（新）、`README.md` | 主機開靜態伺服器，用 `am start … -d "tak://…"` 觸發：確認對話框、下載、安裝、模型可用。再以資料包驗一次 |
| S8 | **不做**（已決定）。原本是套件自訂 `tak://` 動作並自行下載；下載改為完全交給 ATAK 內建機制。設定頁已有「模型包下載網址」欄位（只接受 http／https，例如 GitHub Release），**目前只儲存，不下載**，保留給之後的版本 | `TwVehicleModelsPreferenceFragment.java`（只存設定） | 輸入非 http(s) 網址被拒絕；儲存後摘要顯示網址；沒有任何網路存取 |
| S9 | 已安裝的包一覽：在 log 與一個簡單畫面列出包 id、版本、安裝順序、模型數與取代記錄，並提供「移除」，方便比對各裝置的版本與回復取代。**已實作（未 commit、未上模擬機）**：不加工具列項目，只在 ATAK 設定 > Tool Preferences > Specific Tool Preferences >「臺灣車輛模型」提供設定頁，內容為版本資訊、匯入／更新（以 ATAK 檔案瀏覽器選 `.twvm`，複製到 `import/` 後走既有確認流程）、重新掃描匯入資料夾、離線檢查（SHA-256，唯讀）、已安裝的包一覽與「移除」。套件介面可切換語言：設定頁第一項「套件語言」提供依系統設定、English、中文（臺灣），儲存在 ATAK 偏好設定 `twvm_ui_language`；依系統設定時，任何中文系統語言都顯示臺灣正體中文，其他語言顯示英文，不產生其他中文變體。以 `createConfigurationContext()` 包裝套件自身的 context（`PluginLocale`），不改動 ATAK 的語系；設定頁立即更新，Tool Preferences 項目重新註冊，對話方塊、提示與通知在下次使用時套用，不必重新啟動 ATAK。類別與模型名稱（CoT 識別）與 log 不翻譯；拒絕原因維持與 `tools/verify_pack.py` 相同的英文，中文介面標示為「原因（英文）」 | `TwVehicleModelsPreferenceFragment.java`（新）、`PackInspector.java`（新）、`PackImportController.java`、`PackInstaller.java`（`removePack()`、`copyToImport()`）、`PackConfirmDialog.java`、`TwVehicleModelsPlugin.java`、`PluginLocale.java`（新）、`res/xml/twvm_preferences.xml`（新）、`res/values/strings.xml`（英文，預設）、`res/values-zh-rTW/strings.xml`（新） | 畫面顯示的內容與 `packs/state.json` 一致；移除取代者後，被取代的模型還原；切換語言後設定頁立即改用所選語言 |
| S10 | 文件：模型包格式、版本規則、發布流程、連結格式；寫明模型包不簽章、只應匯入已知來源的包；更新 `atak_docs` 規劃文件第九節 | `README.md`、`atak_docs/docs/atak-3d-models/vehicle-model-requirements.zh-TW.md` | 文件與實作一致；`mkdocs build --strict` 通過 |
| S11 | 正式版：準備提交給 TPP 的原始碼包（含實際的模型 ZIP、不含 `local.properties` 與任何私鑰），提交、下載已簽章的 APK | `tools/build_tpp_source.py`、`tools/check_tpp_exclusions.py`、`tools/stage_tpp_release.py`（新）、`docs/release/tpp-runbook.md`（新）、`app/build.gradle`、`app/proguard-gradle.txt`、`local.properties.example`、`README.md` | 這一步不在模擬機上：開發版 ATAK 不檢查簽章，無法代表正式版。需要一台安裝一般發行版 ATAK-CIV 的裝置，確認套件載入、catalog 內 56 個模型全部註冊、模型包可匯入 |

建議順序（V1 至 V8 已完成）：S1 → S2 → S3 → S4 → S5 → S6 → S7 → S9 → S10 → S11。S11 可以提早用現有的套件先送一次 TPP，及早確認原始碼包的要求。

### S11 的現況（已送 TPP，正式版已在實機驗證）

流程寫在 `docs/release/tpp-runbook.md`：凍結版本 → 檢查（`python tools/build_tpp_source.py --check-only`、以 JDK 17 執行 `gradlew :app:clean :app:assembleCivRelease`、`--verify-build`）→ 由維護者手動上傳到 tak.gov/user_builds → 以 `tools/stage_tpp_release.py` 整理回傳的檔案 → 在一般發行版 ATAK-CIV 上載入 TPP 簽章的 APK 並執行 `tools/acceptance.py` → 是否打 tag 與發布由維護者決定。

已套用的決定：

- **ATAK 版本。** `ATAK_VERSION` 維持 `5.6.0`（manifest 的 `atakApiVersion`）。TPP 簽章的 0.2.0 已在一般發行版 ATAK-CIV 5.7.0.17 的手機上驗證；偵錯版在模擬機的 ATAK-CIV 5.7.0.15 驗證。ATAK 5.6 尚未執行過。
- **版本與名稱。** 第一個 TPP 正式版是 `v0.2.0`（`PLUGIN_VERSION` 不變）。公開的 APK 檔名為 `ATAK-Plugin-TWVehicles-v0.2.0-ATAK-<顯示版本>.apk`；原始碼包的根目錄是 `atak-tw-vehicle-models/`，與 `rootProject.name` 相同，TPP 以它命名 APK。
- **Flavor。** 只保留 `civ`，移除 `mil`、`gov`、`xyz` 與 `src/gov` 的 sourceSet。
- **簽章。** `app/build.gradle` 不再寫死 keystore 與密碼。正式版一律不簽章、不使用任何金鑰，TPP 送件是無金鑰版本，由 TPP 簽章；偵錯版預設使用 Android 的預設偵錯金鑰，也可以用選用的 `debug*` 指向其他金鑰。換了偵錯金鑰後，模擬機上原有的套件要先解除安裝才能再安裝。
- **`-repackageclasses`。** 改成 `app/proguard-gradle.txt` 內的固定值 `atakplugin.twvehicles`，不再於建置時產生被 Git 忽略的檔案，原始碼包因此與本機建置一致。`rootProject.name` 含連字號，不能當套件名稱。

原始碼包的內容：以 `git archive HEAD` 打包，排除 `docs/`、`tools/`、`blender/`、`dev/`、代理工具的資料夾、測試原始碼、`.mcp.json`、`Start-Blender-MCP.cmd` 與 `build.log`，保留 `app/src/main/assets/**` 與 `gradle/versions.gradle`。打包後檢查：沒有 Git LFS 指標檔、catalog 列出的模型全部在包內、都是有效的 ZIP 且 SHA-256 與 `catalog.json` 相同、沒有 keystore 與 `local.properties`、文字檔沒有本機路徑或密碼。`--worktree` 可以把尚未提交的工作目錄打包做預演，產物標為 dirty、檔名註明 NOT-FOR-UPLOAD，不能上傳。

已驗證（2026-11-20）：

- **送 TPP。** 原始碼包（約 5 MB，含實際的模型檔）被接受，TPP 建置成功，回傳檔含已簽章的 APK、R8 對照表與 Fortify 報告。
- **簽章憑證。** APK 由「TAK Product Center ATAK Untrusted Plugin Release」簽章，SHA-256 與 `tools/stage_tpp_release.py` 預設的值相同。
- **正式版在實機上執行。** 手機上的一般發行版 ATAK-CIV 5.7.0.17 接受簽章（log 有 `signature verified`），56 個模型與 3 個別名全部註冊，14 個類別的圖示完整（`tools/icon_sheet.py` missing=0），地圖上載入 3D 模型正常，測試模型包可以安裝與移除，全程沒有當機或無回應。截圖已裁切並模糊處理，放在 `docs/screenshots/`。

仍未驗證：

- ATAK 5.6 上的執行。
- 實機上傾斜地圖檢視 3D 模型的畫面：`adb` 只能模擬單指操作。
- `tools/stage_tpp_release.py` 尚未正式執行：它要求原始碼包的 commit 等於 HEAD，而送件後又新增了只改 README 與 `.blend` 的 commit。

## 7. 未驗證項目

| 項目 | 影響 | 由哪一步釐清 |
|---|---|---|
已由 V1 至 V8 釐清而移出本表的項目：5.7 匯入流程、明文 HTTP、匯入處理器能否拿到檔案、ATAK 未執行時點連結、資料包端到端、先返回再確認、`atak/tmp/` 何時清空、執行中替換模型、單一縮圖重算（結果見第 6 節）。

| 項目 | 影響 | 由哪一步釐清 |
|---|---|---|
| ZIP 內容改變但縮圖沒刪時，面板是否繼續顯示舊縮圖（依快取以主檔名為鍵推斷是，未實測） | 是否一定要在換檔時刪縮圖（目前設計已刪） | S3 的驗收 |
| TAK Server `Marti/sync/content` 下載：靠內容辨認在 V3 已確認可行（無副檔名網址），但未在真的 TAK Server 上測過 | 是否支援這種網址 | 需要可用的 TAK Server |
| Import Manager 以 HTTP 網址匯入（`ImportRemoteFileTask`）時，目的檔 MD5 相同就略過、不呼叫 `beginImport()`，以及覆寫提示 | 重複匯入同一個包時的行為 | S5 的驗收；以每次不同的暫存路徑避開 |
| 從 Data Packages 畫面刪除資料包時，會不會刪到套件 `getDestinationPath()` 回傳的路徑 | 資料包來源的模型包會不會被誤刪 | S5 的驗收 |
| 裝置啟用加密儲存時，手動放入 `import/` 的檔案能否讀取 | 階段一在這類裝置的可用性 | 需要有該設定的裝置 |
| TPP 的提交規則：每個 ATAK 版本是否各建一份（原始碼包的結構、大小與建置已在 0.2.0 送件時確認可行，見 S11 的現況） | 是否要為 ATAK 5.6 另外送件 | 查閱 tak.gov TPP 頁面的說明，或在 5.6 裝置上試裝 |
| TPP 簽章的 APK 在一般發行版 ATAK-CIV 上載入 | 正式版能否使用 | S11，需要實體裝置或安裝發行版 ATAK 的模擬機 |
| 實體裝置、裝置之間互傳、ATAK 5.6 | 發布前要補 | 不在本計畫的模擬機驗收內 |

## 8. 決定事項與待確認事項

### 已決定

| 事項 | 使用者的決定 | 在計畫中的位置 |
|---|---|---|
| 正式版的簽章 | 走 tak.gov TPP 簽章流程 | 5.1 節、S11 |
| 第一個 TPP 正式版 | `v0.2.0`，宣告 API 維持 `5.6.0`；公開名稱 `TWVehicles`；只保留 `civ` flavor；簽章只來自 `local.properties` 的選用設定 | S11 的現況 |
| 下載來源 | 交給 ATAK 原本的機制處理，套件只註冊認得模型包的匯入處理器 | 1.3 節、第 5 節；S8 不做 |
| 名稱衝突 | 外部包可以強制取代 | 3.1 節 |
| 模型包簽章 | 模型包本身不需要簽章（選項 A）；只做第 4 節的完整性檢查 | 4.1 節；S1 不含簽章工具 |
| 匯入前的摘要確認 | 加入，列入必做 | 4.1 節、第 3 節、S3、S5、V8 |
| 外部包之間的取代 | 可以，後安裝者生效 | 3.1 節、S3 |

### 待使用者確認

目前沒有。

### 沿用建議，未經使用者確認

3. **APK 保留內建的 56 個模型。** 新裝置不必先匯入就能使用，之後的模型包可以取代它們。
4. **先做成一包。** 分包可以只更新一部分，但各裝置的版本與安裝順序組合更難管理；在外部包可以互相取代的前提下更是如此。
5. **優先支援的來源：一般 HTTPS 伺服器與資料包。** 兩者都由 ATAK 內建機制處理。TAK Server 的檔案網址沒有副檔名，等 V3 之後的驗證再決定是否列為支援。
