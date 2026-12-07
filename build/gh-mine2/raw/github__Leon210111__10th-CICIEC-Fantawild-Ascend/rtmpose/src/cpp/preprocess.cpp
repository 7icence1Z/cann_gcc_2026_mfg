#include <opencv2/opencv.hpp>
#include <cstring>

extern "C" {

// Step 1: affine warp only, output BGR uint8 (N, out_h, out_w, 3)
// bboxes: (N, 4) float32 [x1,y1,x2,y2]
// out_imgs: (N, out_h, out_w, 3) uint8
// out_centers: (N, 2) float32
// out_scales:  (N, 2) float32
void top_down_affine_batch(
    const uint8_t* img, int img_h, int img_w,
    const float* bboxes, int n,
    int out_w, int out_h,
    uint8_t* out_imgs,
    float* out_centers,
    float* out_scales)
{
    float aspect = (float)out_w / out_h;
    cv::Mat src(img_h, img_w, CV_8UC3, (void*)img);

    #pragma omp parallel for
    for (int i = 0; i < n; i++) {
        float x1 = bboxes[i*4+0], y1 = bboxes[i*4+1];
        float x2 = bboxes[i*4+2], y2 = bboxes[i*4+3];

        float cx = (x1 + x2) * 0.5f;
        float cy = (y1 + y2) * 0.5f;
        float bw = (x2 - x1) * 1.25f;
        float bh = (y2 - y1) * 1.25f;

        // reshape to fixed aspect ratio
        if (bw > bh * aspect) bh = bw / aspect;
        else                   bw = bh * aspect;

        out_centers[i*2+0] = cx;
        out_centers[i*2+1] = cy;
        out_scales[i*2+0]  = bw;
        out_scales[i*2+1]  = bh;

        // build affine matrix matching Python get_warp_matrix (rot=0)
        // use double precision to match Python float64
        double src_dir_x = 0.0, src_dir_y = -bw * 0.5;
        double dst_dir_x = 0.0, dst_dir_y = -out_w * 0.5;

        cv::Point2f src_pts[3], dst_pts[3];
        src_pts[0] = {(float)cx, (float)cy};
        src_pts[1] = {(float)(cx + src_dir_x), (float)(cy + src_dir_y)};
        src_pts[2] = {(float)(cx + src_dir_x - src_dir_y), (float)(cy + src_dir_y + src_dir_x)};

        dst_pts[0] = {(float)(out_w*0.5), (float)(out_h*0.5)};
        dst_pts[1] = {(float)(out_w*0.5 + dst_dir_x), (float)(out_h*0.5 + dst_dir_y)};
        dst_pts[2] = {(float)(out_w*0.5 + dst_dir_x - dst_dir_y), (float)(out_h*0.5 + dst_dir_y + dst_dir_x)};

        cv::Mat M = cv::getAffineTransform(src_pts, dst_pts);
        cv::Mat dst(out_h, out_w, CV_8UC3,
                    out_imgs + i * out_h * out_w * 3);
        cv::warpAffine(src, dst, M, {out_w, out_h},
                       cv::INTER_LINEAR, cv::BORDER_CONSTANT, {114,114,114});
    }
}

// Step 2: BGR uint8 -> float32 NCHW with normalize
// mean/std: (3,) in BGR order
// out_tensor: (N, 3, out_h, out_w) float32
void normalize_nchw_batch(
    const uint8_t* imgs, int n, int out_h, int out_w,
    const float* mean, const float* std,
    float* out_tensor)
{
    int hw = out_h * out_w;
    #pragma omp parallel for
    for (int i = 0; i < n; i++) {
        const uint8_t* src = imgs + i * hw * 3;
        float* dst_b = out_tensor + i * 3 * hw;
        float* dst_g = dst_b + hw;
        float* dst_r = dst_g + hw;
        for (int j = 0; j < hw; j++) {
            dst_b[j] = (src[j*3+0] - mean[0]) / std[0];
            dst_g[j] = (src[j*3+1] - mean[1]) / std[1];
            dst_r[j] = (src[j*3+2] - mean[2]) / std[2];
        }
    }
}

} // extern "C"
