# 官方 tbest 真值下的真实 gap 图

`榜单显示-重算` 为负 = 该题在最近刷新后又被别人推快了、榜单还没重算。

| 题 | 榜单显示 | 重算 | 差 | 要补的格子 | 已到顶的格子 | 最近更新 |
|---|---|---|---|---|---|---|
| #1 点云计算：BallQuery | 97.42 | 97.42 | -0.00 | - | TP1, TP2, TP3, TP4, TP5, TP6, TP7, TP8 | 11-16 14:09 |
| #2 点云计算：FurthestPointSample | 90.34 | 90.34 | +0.00 | - | TP1, TP2, TP3, TP4, TP5, TP6, TP7, TP8 | 11-14 02:48 |
| #3 点云计算：GridCluster | 91.14 | 91.14 | +0.00 | - | TP1, TP2, TP3, TP4, TP5, TP6, TP7, TP8 | 11-16 13:17 |
| #4 点云计算：Radius | 71.45 | 71.45 | -0.00 | TP1 x2.57; TP7 x2.54; TP8 x1.45 | TP2, TP3, TP4, TP5, TP6 | 11-16 13:10 |
| #5 仿真计算：ComplexAbs | 96.92 | 96.92 | -0.00 | - | TP1, TP2, TP3, TP4, TP5, TP6, TP7, TP8 | 11-15 22:19 |
| #6 仿真计算：ComplexDiv | 82.89 | 82.89 | +0.00 | TP1 x1.21; TP3 x1.22; TP7 x1.28 | TP2, TP4, TP5, TP6, TP8 | 11-16 12:34 |
| #7 仿真计算：ComplexExp | 96.47 | 96.47 | +0.00 | - | TP1, TP2, TP3, TP4, TP5, TP6, TP7, TP8 | 11-15 08:46 |
| #8 仿真计算：FourierTransform2D | 91.03 | 91.03 | +0.00 | - | TP1, TP2, TP3, TP4, TP5, TP6, TP7, TP8 | 11-16 04:30 |
| #9 仿真计算：FusedPropStep | 94.90 | 91.97 | -2.93 | TP4 x1.17 | TP1, TP2, TP3, TP5, TP6, TP7, TP8 | 11-16 14:59 |
| #10 机器人抓取：CylinderQuery | 92.84 | 92.84 | +0.00 | - | TP1, TP2, TP3, TP4, TP5, TP6, TP7, TP8 | 11-16 14:03 |
| #11 图计算：GatherCoo | 76.50 | 76.20 | -0.30 | TP3 x1.81; TP4 x1.25; TP7 x1.24 | TP1, TP2, TP5, TP6, TP8 | 11-16 15:02 |
| #12 图计算：RandomWalk | 89.65 | 89.65 | +0.00 | TP8 x1.25 | TP1, TP2, TP3, TP4, TP5, TP6, TP7 | 11-15 20:40 |
| #13 图计算：SegmentMinCsr | 61.64 | 54.92 | -6.72 | TP1 x1.19; TP2 x1.70; TP3 x1.78; TP5 x1.42; TP6 x1.30; TP7 x2.20; TP8 x1.74 | TP4 | 11-16 15:05 |
| #14 图计算：SpmmSum | 95.63 | 95.63 | +0.00 | - | TP1, TP2, TP3, TP4, TP5, TP6, TP7, TP8 | 11-16 10:51 |
| #15 图计算：Spspmm | 80.20 | 78.74 | -1.46 | TP2 x2.94; TP8 x2.85 | TP1, TP3, TP4, TP5, TP6, TP7 | 11-16 15:02 |
| (旧) 仿真计算：ComplexExp | 88.82 | 91.52 | +2.70 | TP1 x1.22; TP5 x1.20 | TP2, TP3, TP4, TP6, TP7, TP8 | 11-13 13:49 |

## 肉在哪个用例、多大量级

| 题 | 用例 | 榜首 us | tbest us | 倍数 | 量级 |
|---|---|---|---|---|---|
| #4 点云计算：Radius | TP1 | 23.6 | 9.2 | 2.57 | us |
| #4 点云计算：Radius | TP7 | 23.3 | 9.2 | 2.54 | us |
| #4 点云计算：Radius | TP8 | 9.0 | 6.2 | 1.45 | us |
| #6 仿真计算：ComplexDiv | TP1 | 4.2 | 3.5 | 1.21 | us |
| #6 仿真计算：ComplexDiv | TP3 | 6.7 | 5.5 | 1.22 | us |
| #6 仿真计算：ComplexDiv | TP7 | 4.4 | 3.4 | 1.28 | us |
| #9 仿真计算：FusedPropStep | TP4 | 371.1 | 316.5 | 1.17 | 0.1ms |
| #11 图计算：GatherCoo | TP3 | 22.2 | 12.3 | 1.81 | us |
| #11 图计算：GatherCoo | TP4 | 8.7 | 7.0 | 1.25 | us |
| #11 图计算：GatherCoo | TP7 | 5.0 | 4.0 | 1.24 | us |
| #12 图计算：RandomWalk | TP8 | 13.3 | 10.7 | 1.25 | us |
| #13 图计算：SegmentMinCsr | TP1 | 4.4 | 3.7 | 1.19 | us |
| #13 图计算：SegmentMinCsr | TP2 | 6.7 | 3.9 | 1.70 | us |
| #13 图计算：SegmentMinCsr | TP3 | 825.6 | 464.1 | 1.78 | 0.1ms |
| #13 图计算：SegmentMinCsr | TP5 | 2080.1 | 1459.8 | 1.42 | ms |
| #13 图计算：SegmentMinCsr | TP6 | 2021.4 | 1554.2 | 1.30 | ms |
| #13 图计算：SegmentMinCsr | TP7 | 29.6 | 13.4 | 2.20 | us |
| #13 图计算：SegmentMinCsr | TP8 | 18.3 | 10.5 | 1.74 | us |
| #15 图计算：Spspmm | TP2 | 68.2 | 23.2 | 2.94 | us |
| #15 图计算：Spspmm | TP8 | 61.2 | 21.5 | 2.85 | us |
| (旧) 仿真计算：ComplexExp | TP1 | 4.8 | 4.0 | 1.22 | us |
| (旧) 仿真计算：ComplexExp | TP5 | 4.7 | 3.9 | 1.20 | us |