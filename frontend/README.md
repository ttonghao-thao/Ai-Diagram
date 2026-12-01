# React 工作台

工作台的职责和数据流见 [架构](../ARCHITECTURE.md)。本目录执行 `npm ci` 后，可用 `npm run dev` 联调。Vite 将开发请求代理到本机 `127.0.0.1:8000`。`npm run build` 产出供 FastAPI 挂载的 `dist/`，后端单独启动方式见 [本地启动](../README.md#本地启动)。
