// 本地语法桩：只模仿 op_host/radius.cpp 用到的 API 形状，不追求与 CANN 完全一致。
#pragma once

#include <cstddef>
#include <cstdint>
#include <initializer_list>

#include "acl/acl.h"

namespace ge {
typedef uint32_t graphStatus;
static const graphStatus GRAPH_SUCCESS = 0u;
static const graphStatus GRAPH_FAILED = 1u;

enum DataType { DT_FLOAT = 0, DT_FLOAT16 = 1, DT_INT64 = 9 };
enum Format { FORMAT_ND = 0 };

class TensorDesc {
public:
    DataType GetDataType() const { return DT_FLOAT; }
};
typedef graphStatus (*InferShapeFn)(void *);
typedef graphStatus (*InferDataTypeFn)(void *);
}  // namespace ge

namespace gert {

class Shape {
public:
    int64_t GetDim(size_t) const { return 0; }
    size_t GetDimNum() const { return 1; }
};

class StorageShape {
public:
    const Shape &GetStorageShape() const { return shape_; }
private:
    Shape shape_;
};

class RuntimeAttrs {
public:
    const float *GetFloat(size_t) const { return nullptr; }
    const int64_t *GetInt(size_t) const { return nullptr; }
    const bool *GetBool(size_t) const { return nullptr; }
};

class Tensor {
public:
    void *GetAddr() const { return nullptr; }
};

class TilingContext {
public:
    const void *GetPlatformInfo() const { return nullptr; }
    const StorageShape *GetInputShape(size_t) const { return nullptr; }
    const ge::TensorDesc *GetInputDesc(size_t) const { return &desc_; }
    const RuntimeAttrs *GetAttrs() const { return nullptr; }
    template <typename T>
    T *GetTilingData() const { return reinterpret_cast<T *>(data_); }
    ge::graphStatus SetBlockDim(int32_t) { return ge::GRAPH_SUCCESS; }
    // [v2027 · 补桩] 官方签名（CANN 9.0/9.1 TilingContext）：
    //   ge::graphStatus SetScheduleMode(const uint32_t schedule_mode);
    // 真桩没有这个成员 ⇒ 只在本副本里补上，用来证明 v2027 的那一行**语法/实参类型**与官方一致。
    ge::graphStatus SetScheduleMode(const uint32_t) { return ge::GRAPH_SUCCESS; }
    size_t *GetWorkspaceSizes(size_t) { return &ws_; }
    aclrtStream GetStream() const { return nullptr; }
    const Tensor *GetInputTensor(size_t) const { return nullptr; }
    const Tensor *GetOutputTensor(size_t) const { return nullptr; }
private:
    ge::TensorDesc desc_;
    mutable char data_[64] = {0};
    size_t ws_ = 0;
};

class InferShapeContext {};
class InferDataTypeContext {};

}  // namespace gert

namespace optiling {
typedef gert::TilingContext TilingContext;
}

// ---- 属性/输入类型枚举（真机定义在 ascendc/opdev/op_def.h 一类的头里） ----
static const int32_t REQUIRED = 0;
static const int32_t OPTIONAL = 1;
static const int32_t DTYPE_FLOAT = 0;   // ge::DT_FLOAT
static const int32_t DTYPE_FLOAT16 = 1; // ge::DT_FLOAT16
static const int32_t DTYPE_INT64 = 9;   // ge::DT_INT64

namespace ops {

class OpDef {
public:
    explicit OpDef(const char *) {}

    class Param {
    public:
        Param &ParamType(int32_t) { return *this; }
        Param &DataType(std::initializer_list<ge::DataType>) { return *this; }
        Param &Format(std::initializer_list<ge::Format>) { return *this; }
    };

    class AttrDef {
    public:
        AttrDef &AttrType(int32_t) { return *this; }
        AttrDef &Float(double) { return *this; }
        AttrDef &Int(int64_t) { return *this; }
        AttrDef &Bool(bool = false) { return *this; }
    };

    class AICoreDef {
    public:
        AICoreDef &SetTiling(ge::graphStatus (*)(gert::TilingContext *)) { return *this; }
        AICoreDef &AddConfig(const char *) { return *this; }
    };

    Param Input(const char *) { return Param(); }
    Param Output(const char *) { return Param(); }
    AttrDef Attr(const char *) { return AttrDef(); }
    OpDef &SetInferShape(ge::graphStatus (*)(gert::InferShapeContext *)) { return *this; }
    OpDef &SetInferDataType(ge::graphStatus (*)(gert::InferDataTypeContext *)) { return *this; }
    AICoreDef AICore() { return AICoreDef(); }
};

}  // namespace ops

#define OP_ADD(cls)
