# 高等数学之线性代数 · 笔记资料库

B 站公开课《高等数学之线性代数》的配套图文笔记，101 篇合订为单页，含 361 张 SVG 插图与 MathJax 公式渲染。

- 在线版：https://zrx-11.github.io/linear-algebra-notes/
- 原视频：https://www.bilibili.com/video/BV1in1CzmEW2/

## 本地阅读

解压后的目录保持完整，双击 `index.html` 即可离线打开。页面依赖 `assets/` 下的插图、MathJax 与样式表，请勿单独移动 `index.html`。

## 目录

- `index.html`：图文合订本入口（101 篇）
- `assets/figures/`：按 c01–c10 章节分目录的 SVG 插图
- `assets/mathjax/`：MathJax 3.2.2 公式渲染组件
- `assets/style.css`、`assets/app.js`、`assets/particles.js`：页面样式与交互
- `build.py`、`issues.json`：原作者的构建脚本与校对记录

## 部署

GitHub Pages 从 `gh-pages` 分支发布。推送到 `main` 后，`.github/workflows/sync-gh-pages.yml` 会自动把 `main` 同步到 `gh-pages`，Pages 随之重新构建。

笔记内容版权归原作者所有，本仓库仅作个人学习存档与在线阅读。
