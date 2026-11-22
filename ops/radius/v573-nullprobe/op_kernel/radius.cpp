// =====================================================================
// [v573-nullprobe]  绌烘牳鎺㈤拡 鈥斺€?鍞竴鐩殑锛氶噺鍒ら鏈轰笂銆屼竴涓悎娉曠殑绌烘牳銆嶈澶氬皯 碌s
//
// 鍔ㄦ満锛堢敤鎴?2026-11-22 18:1x 瀹氾級锛?//   `route` 鍦ㄦ湰鏈洪噺鍒般€?.8 KB / 250 琛岀殑鏋佺畝鏍搞€? 15.40 碌s锛坉evice event锛? 瀵?脳 20 reps锛夈€?//   鐢ㄦ埛鍒ゆ柇杩欎釜鏁?*浠嶇劧澶珮**锛堟棣?c1 = 5.313 碌s锛夆噿 鎬€鐤戞垜浠墍璋?鏋佺畝"閲岃繕鏈夋鏋朵晶
//   鍏嶄笉鎺夌殑鎴愭湰娌″墺骞插噣銆備簬鏄?*鍐欎竴涓湡姝ｄ粈涔堥兘涓嶅仛鐨勬牳**锛岀洿鎺ヤ笂鍒ら骞冲彴锛?//   鍙鍒ゆ垚 **Wrong Answer**锛堣€屼笉鏄?Compile Error / TLE锛夛紝骞冲彴灏变細鍥炰紶**鐢ㄦ椂**锛?//   閭ｄ竴鍒楄鏁板氨鏄€屽垽棰樻満 + 杩欏 ABI 鐨勬渶灏忓悎娉曞惎鍔ㄦ垚鏈€嶇殑**纭笂鐣?*銆?//
// 鏈牳琛屼负锛氳瀹屽叆鍙傚湴鍧€鍚?*绔嬪嵆杩斿洖**锛屼竴娆?GM 璇汇€佷竴娆?GM 鍐欍€佷竴娆?UB 璁块棶閮芥病鏈夈€?//   鈬?杈撳嚭缂撳啿淇濇寔骞冲彴棰勫～鍊硷紙0锛夆噿 鍏牸蹇呯劧 Wrong Answer锛堜笉鏄?CE銆佷笉鏄?TLE锛夛紱
//   鈬?鍏牸鐢ㄦ椂鍚屾椂鍥炴潵锛屼竴鍙戞崲鍏釜鏁版嵁鐐广€?//
// 涓?v561-bare锛?.8 KB / 169 琛岋級鐨勫樊鍒紝鍙墿涓ゆ潯锛?//   鈶?杩?tiling 閮戒笉璇伙紙v561-bare 璇?8 涓瓧娈碉細n/m/k/bx/by/ign/r2/r锛夛紱
//   鈶?杩炴爣閲忔壂鎻忓惊鐜兘涓嶈繘锛坴561-bare 浼氶€愭煡璇㈡壂 `[0,n)`锛夈€?//   `REGISTER_TILING_DEFAULT` **蹇呴』鐣?*锛氱己瀹冩椂妗嗘灦鐢熸垚鐨?kernel 鑳舵按浼氭姤
//   `no matching function for call to 'radius_0_tilingkey'` + `Radius do not registe
//   tiling struct!!!`锛?026-11-22 鐪熸満 BUILD_RC=2 瀹炴祴锛夈€傚畠鏄?*缂栬瘧鏈熷０鏄?*锛岃繍琛屾椂闆舵垚鏈€?//   鍏ュ彛**涓嶈兘鏄ā鏉?*锛堟鏋舵寜鍚嶅瓧鐩磋皟锛宍couldn't infer template argument 'DT_X'`锛屽悓鏃ュ疄娴嬶級銆?//
// 鏈寘**涓嶆槸鍊欓€夊疄鐜?*锛屽彧浣滀华鍣ㄣ€傝鏁板嚭鏉ュ嵆灏佸瓨銆?// =====================================================================
#include "kernel_operator.h"
#include "radius_tiling.h"

extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                             GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    // 缂栬瘧鏈熺櫥璁?tiling 缁撴瀯锛堣繍琛屾椂闆舵垚鏈€侀浂 DMA锛夛紝缂轰簡妗嗘灦鑳舵按缂栦笉杩?    REGISTER_TILING_DEFAULT(RadiusTilingData);
    // 涓€涓瓧鑺傞兘涓嶇锛氫笉璇?tiling銆佷笉璇昏緭鍏ャ€佷笉鍐欒緭鍑恒€佷笉鐢宠 UB
    (void)x;
    (void)y;
    (void)ptr_x;
    (void)ptr_y;
    (void)out;
    (void)workspace;
    (void)tiling;
}

