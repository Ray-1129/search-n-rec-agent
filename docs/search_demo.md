# Week 1 三列检索演示

启动服务：`.\.venv\Scripts\python.exe -m uvicorn main:app --reload`。

打开 http://127.0.0.1:8000/compare ，输入查询或点击 A/B/C 示例，再点击“开始对比”。每次顺序调用 POST /search 的 bm25、vector、hybrid 三种模式，独立展示错误。首次向量查询会加载本地模型，建议演示前预热。

每次完成后下载 CSV 对比表和 JSON 原始结果。下载文件保存在浏览器下载目录，不会自动写入仓库。CSV 带 UTF-8 BOM；JSON 保留原始响应、错误及客户端耗时。修改输入不会改变已经完成的导出快照，需要重新查询。

三个验收查询统一使用 top_k=10：

1. 宝宝辅食奶锅
2. 100元左右的小奶锅
3. 不要涂层的不锈钢锅

## 配合 /docs 现场调用

点击页面右上角 API 文档，展开 POST /search，点击 Try it out，输入以下 JSON 后 Execute：

```json
{"query":"宝宝辅食奶锅","top_k":10,"method":"bm25"}
```

依次将 method 改为 vector、hybrid。此请求与页面相同，可配合下载的表格讲解。独立 POST /search/vector 也保留，请求只需要 query 和 top_k。

## 解释边界

分数分别是 BM25、cosine、RRF，不能直接横向比较数值。对比商品相关性、价格、材质、涂层和来源。接口不执行硬过滤，未知属性不是满足条件；“100元左右”的评估范围需要预先约定。耗时包括请求及首次加载，顺序执行时缓存也会变化，不能当作性能基准。完整三查询差异分析仍需运行后人工完成。
