# 換個倒向，手臂還能把屋頂放好嗎？

[回到兩階段成果](../../README.md#側倒的屋頂)　·　[如何判定成功](../advanced-level/house-assembly-protocol.md)　·　[時間與影像來源](media/strips/SOURCE.md)

**先選一列，再點題號展開兩次實測。** 固定紅頂與綠橋的中心位置（XY）和平面朝向（yaw），讓紅頂分別以兩個三角端面著地。左欄的 −90° 與右欄的 +90° 表示紅頂起初繞自身軸側倒的角度（roll）。因為每組的平面朝向不同，正負號無法直接換算成畫面的左右。

每組的兩次操作都從同一擺位重新開始，使用同一份由 55 筆示範訓練的模型與 G4 控制器。

| 想比較什麼 | 起點數 | 建議先看 |
|:---|---:|:---|
| [只成功一邊](#只有一邊通過) | **6** | 9324-68 和 69 在第 440 步，一個仍側倒，一個已扶正。 |
| [兩邊都失敗](#兩邊都沒能起推) | **1** | 9324-72 和 73 都接近紅頂，卻沒能開始推。 |
| [兩邊都成功](#兩邊都通過) | **17** | 9324-64 和 65 都放穩了，但後者曾碰橋。 |

**讀圖方式**　從左到右、由上到下。前三格是第 0、174、204 步，第二排是第 236、270、440 步。先比較兩張圖的第六格，再看有沒有接著夾取與放置。點圖可放大，空格代表沒有後續存檔。

第三排依序是第 662、1,080、1,200 步的影像。第 1,080 步的畫面於下一步存檔。40 題成功案例的最後影像都早於第 1,178 步的判定，支撐、速度與接觸請以物理紀錄為準。

## 只有一邊通過

五組只有 +90° 通過，一組只有 −90° 通過。先看 9324-68 的推動，再看 9324-56 的放置。

<details>
<summary><b>9324-68 與 9324-69</b>　只有 +90° 通過</summary>

<table>
<tr><th width="50%">−90°　9324-68 · 未過，推後仍側倒</th><th width="50%">+90°　9324-69 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-68.webp"><img src="media/strips/9324-68.webp" alt="9324-68 前視，6 格"></a></td>
<td valign="top"><a href="media/strips/9324-69.webp"><img src="media/strips/9324-69.webp" alt="9324-69 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 440 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

**9324-68**　第 440 步屋頂仍傾斜約 90°，沒有繼續抓放。右欄同一時刻已經直立。

起始平面朝向　紅頂 131.3° · 綠橋 18.4°

</details>

<details>
<summary><b>9324-56 與 9324-57</b>　只有 +90° 通過</summary>

<table>
<tr><th width="50%">−90°　9324-56 · 未過，放置偏移</th><th width="50%">+90°　9324-57 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-56.webp"><img src="media/strips/9324-56.webp" alt="9324-56 前視，9 格"></a></td>
<td valign="top"><a href="media/strips/9324-57.webp"><img src="media/strips/9324-57.webp" alt="9324-57 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,200 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

**9324-56**　屋頂已由綠橋支撐，但最後 30 步沿橋跨方向的偏差約 16.32 mm，超過 15 mm。看起來放好了，仍未通過。

起始平面朝向　紅頂 123.8° · 綠橋 23.8°

</details>

<details>
<summary><b>9324-66 與 9324-67</b>　只有 −90° 通過</summary>

<table>
<tr><th width="50%">−90°　9324-66 · 通過</th><th width="50%">+90°　9324-67 · 未過，預估間隙不足</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-66.webp"><img src="media/strips/9324-66.webp" alt="9324-66 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-67.webp"><img src="media/strips/9324-67.webp" alt="9324-67 前視，6 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 440 步結束</td></tr>
</table>

**9324-67**　規劃時估計，紅頂翻轉途中與橋的間隙僅 1.30 mm，工具與橋的間隙也低於要求的 5 mm，因此沒有起推。

起始平面朝向　紅頂 150.2° · 綠橋 70.7°

</details>

<details>
<summary><b>9325-56 與 9325-57</b>　只有 +90° 通過</summary>

<table>
<tr><th width="50%">−90°　9325-56 · 未過，預估間隙不足</th><th width="50%">+90°　9325-57 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-56.webp"><img src="media/strips/9325-56.webp" alt="9325-56 前視，6 格"></a></td>
<td valign="top"><a href="media/strips/9325-57.webp"><img src="media/strips/9325-57.webp" alt="9325-57 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 440 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

**9325-56**　規劃預估屋頂與橋的間隙為負值，沒有執行推動。這是預測的重疊，無法據此認定發生了實際撞擊。

起始平面朝向　紅頂 134.9° · 綠橋 24.0°

</details>

<details>
<summary><b>9325-60 與 9325-61</b>　只有 +90° 通過</summary>

<table>
<tr><th width="50%">−90°　9325-60 · 未過，未能起推</th><th width="50%">+90°　9325-61 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-60.webp"><img src="media/strips/9325-60.webp" alt="9325-60 前視，6 格"></a></td>
<td valign="top"><a href="media/strips/9325-61.webp"><img src="media/strips/9325-61.webp" alt="9325-61 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 440 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

**9325-60**　手掌軸向誤差達 2.16 mm，超過 2 mm 的起推條件。

起始平面朝向　紅頂 169.4° · 綠橋 12.2°

</details>

<details>
<summary><b>9325-66 與 9325-67</b>　只有 +90° 通過</summary>

<table>
<tr><th width="50%">−90°　9325-66 · 未過，未能起推</th><th width="50%">+90°　9325-67 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-66.webp"><img src="media/strips/9325-66.webp" alt="9325-66 前視，6 格"></a></td>
<td valign="top"><a href="media/strips/9325-67.webp"><img src="media/strips/9325-67.webp" alt="9325-67 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 440 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

**9325-66**　手掌軸向誤差達 2.22 mm，超過 2 mm 的起推條件。

起始平面朝向　紅頂 135.7° · 綠橋 30.8°

</details>

[回對照表](#換個倒向手臂還能把屋頂放好嗎)

## 兩邊都沒能起推

這組的兩次失敗都發生在扶正之前。

<details>
<summary><b>9324-72 與 9324-73</b>　兩邊都沒起推</summary>

<table>
<tr><th width="50%">−90°　9324-72 · 未過，未能起推</th><th width="50%">+90°　9324-73 · 未過，未能起推</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-72.webp"><img src="media/strips/9324-72.webp" alt="9324-72 前視，6 格"></a></td>
<td valign="top"><a href="media/strips/9324-73.webp"><img src="media/strips/9324-73.webp" alt="9324-73 前視，6 格"></a></td>
</tr>
<tr><td align="center">第 440 步結束</td><td align="center">第 440 步結束</td></tr>
</table>

**9324-72 與 9324-73**　兩次都接近了積木。起推檢查時，手掌軸向誤差最大值分別為 2.27 與 2.77 mm，都超過 2 mm。第 73 題的指腹誤差也超過 2.5 mm。

起始平面朝向　紅頂 40.0° · 綠橋 4.8°

</details>

[回對照表](#換個倒向手臂還能把屋頂放好嗎)

## 兩邊都通過

前兩組各有一次短暫碰橋。碰橋另作安全紀錄，成功仍依原任務條件判定。

<details>
<summary><b>9324-64 與 9324-65</b>　兩邊通過，其中一次碰橋</summary>

<table>
<tr><th width="50%">−90°　9324-64 · 通過</th><th width="50%">+90°　9324-65 · 通過，曾碰橋</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-64.webp"><img src="media/strips/9324-64.webp" alt="9324-64 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-65.webp"><img src="media/strips/9324-65.webp" alt="9324-65 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

**9324-65**　右指碰到綠橋，接觸力峰值為 0.587 N。接觸在第 662 步的畫面前已經結束。

起始平面朝向　紅頂 68.2° · 綠橋 45.6°

</details>

<details>
<summary><b>9325-68 與 9325-69</b>　兩邊通過，其中一次碰橋</summary>

<table>
<tr><th width="50%">−90°　9325-68 · 通過，曾碰橋</th><th width="50%">+90°　9325-69 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-68.webp"><img src="media/strips/9325-68.webp" alt="9325-68 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-69.webp"><img src="media/strips/9325-69.webp" alt="9325-69 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

**9325-68**　左指碰到綠橋，接觸力峰值為 0.710 N。接觸在第 662 步的畫面前已經結束。

起始平面朝向　紅頂 98.7° · 綠橋 32.1°

</details>

<details>
<summary><b>9324-58 與 9324-59</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9324-58 · 通過</th><th width="50%">+90°　9324-59 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-58.webp"><img src="media/strips/9324-58.webp" alt="9324-58 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-59.webp"><img src="media/strips/9324-59.webp" alt="9324-59 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 0.9° · 綠橋 133.1°

</details>

<details>
<summary><b>9324-60 與 9324-61</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9324-60 · 通過</th><th width="50%">+90°　9324-61 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-60.webp"><img src="media/strips/9324-60.webp" alt="9324-60 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-61.webp"><img src="media/strips/9324-61.webp" alt="9324-61 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 155.9° · 綠橋 86.1°

</details>

<details>
<summary><b>9324-62 與 9324-63</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9324-62 · 通過</th><th width="50%">+90°　9324-63 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-62.webp"><img src="media/strips/9324-62.webp" alt="9324-62 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-63.webp"><img src="media/strips/9324-63.webp" alt="9324-63 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 118.9° · 綠橋 136.0°

</details>

<details>
<summary><b>9324-70 與 9324-71</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9324-70 · 通過</th><th width="50%">+90°　9324-71 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-70.webp"><img src="media/strips/9324-70.webp" alt="9324-70 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-71.webp"><img src="media/strips/9324-71.webp" alt="9324-71 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 141.4° · 綠橋 138.9°

</details>

<details>
<summary><b>9324-74 與 9324-75</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9324-74 · 通過</th><th width="50%">+90°　9324-75 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-74.webp"><img src="media/strips/9324-74.webp" alt="9324-74 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-75.webp"><img src="media/strips/9324-75.webp" alt="9324-75 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 38.5° · 綠橋 83.1°

</details>

<details>
<summary><b>9324-76 與 9324-77</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9324-76 · 通過</th><th width="50%">+90°　9324-77 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-76.webp"><img src="media/strips/9324-76.webp" alt="9324-76 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-77.webp"><img src="media/strips/9324-77.webp" alt="9324-77 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 6.2° · 綠橋 55.1°

</details>

<details>
<summary><b>9324-78 與 9324-79</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9324-78 · 通過</th><th width="50%">+90°　9324-79 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9324-78.webp"><img src="media/strips/9324-78.webp" alt="9324-78 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9324-79.webp"><img src="media/strips/9324-79.webp" alt="9324-79 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 179.5° · 綠橋 10.9°

</details>

<details>
<summary><b>9325-58 與 9325-59</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9325-58 · 通過</th><th width="50%">+90°　9325-59 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-58.webp"><img src="media/strips/9325-58.webp" alt="9325-58 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-59.webp"><img src="media/strips/9325-59.webp" alt="9325-59 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 130.9° · 綠橋 164.3°

</details>

<details>
<summary><b>9325-62 與 9325-63</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9325-62 · 通過</th><th width="50%">+90°　9325-63 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-62.webp"><img src="media/strips/9325-62.webp" alt="9325-62 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-63.webp"><img src="media/strips/9325-63.webp" alt="9325-63 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 155.7° · 綠橋 70.7°

</details>

<details>
<summary><b>9325-64 與 9325-65</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9325-64 · 通過</th><th width="50%">+90°　9325-65 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-64.webp"><img src="media/strips/9325-64.webp" alt="9325-64 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-65.webp"><img src="media/strips/9325-65.webp" alt="9325-65 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 83.6° · 綠橋 141.0°

</details>

<details>
<summary><b>9325-70 與 9325-71</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9325-70 · 通過</th><th width="50%">+90°　9325-71 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-70.webp"><img src="media/strips/9325-70.webp" alt="9325-70 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-71.webp"><img src="media/strips/9325-71.webp" alt="9325-71 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 111.3° · 綠橋 60.9°

</details>

<details>
<summary><b>9325-72 與 9325-73</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9325-72 · 通過</th><th width="50%">+90°　9325-73 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-72.webp"><img src="media/strips/9325-72.webp" alt="9325-72 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-73.webp"><img src="media/strips/9325-73.webp" alt="9325-73 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 102.5° · 綠橋 85.2°

</details>

<details>
<summary><b>9325-74 與 9325-75</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9325-74 · 通過</th><th width="50%">+90°　9325-75 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-74.webp"><img src="media/strips/9325-74.webp" alt="9325-74 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-75.webp"><img src="media/strips/9325-75.webp" alt="9325-75 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 131.4° · 綠橋 99.5°

</details>

<details>
<summary><b>9325-76 與 9325-77</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9325-76 · 通過</th><th width="50%">+90°　9325-77 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-76.webp"><img src="media/strips/9325-76.webp" alt="9325-76 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-77.webp"><img src="media/strips/9325-77.webp" alt="9325-77 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 77.8° · 綠橋 67.0°

</details>

<details>
<summary><b>9325-78 與 9325-79</b>　兩邊通過</summary>

<table>
<tr><th width="50%">−90°　9325-78 · 通過</th><th width="50%">+90°　9325-79 · 通過</th></tr>
<tr>
<td valign="top"><a href="media/strips/9325-78.webp"><img src="media/strips/9325-78.webp" alt="9325-78 前視，8 格"></a></td>
<td valign="top"><a href="media/strips/9325-79.webp"><img src="media/strips/9325-79.webp" alt="9325-79 前視，8 格"></a></td>
</tr>
<tr><td align="center">第 1,178 步結束</td><td align="center">第 1,178 步結束</td></tr>
</table>

起始平面朝向　紅頂 10.3° · 綠橋 23.4°

</details>

[回對照表](#換個倒向手臂還能把屋頂放好嗎)

## 怎麼算這批成績

17 組各通過 2 題，6 組各通過 1 題，另 1 組兩題都失敗，合計 **40/48**。按倒向拆開，−90° 為 18/24，+90° 為 22/24。每個條件只跑一次，不能由此斷定哪個倒向在其他場景都更容易。這 48 題已經包含在首頁的新擺位成績內。

[實驗設計](../advanced-level/house-side-transfer.md)　·　[初始位置與角度](../advanced-level/evidence/side-transfer-inputs.csv)　·　[判定逐題表](../advanced-level/evidence/transfer55-a-g4-9324-9325.csv)　·　[失敗與接觸紀錄](../advanced-level/evidence/transfer55-diagnostics.csv)
