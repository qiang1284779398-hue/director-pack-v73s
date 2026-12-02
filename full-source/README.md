# 完整包构建入口

GitHub Actions 已准备好完整包集成器。由于 GitHub 仓库目前只有 v8.9.21 评分器覆盖层，没有用户的完整导演包源 ZIP，不能把覆盖层冒充完整包。

请将原始完整包 ZIP 上传到本目录，且目录中只能有一个 ZIP：
- 文件夹：full-source/
- 文件名可自定义
- 必须是完整的 v8.9.20-NovelScoreX 接入版 ZIP，不是之前生成的 v8.9.21 覆盖包

上传提交后，GitHub Actions 会自动：
1. 解压完整原包；
2. 保留原版 novelctl.py 的全部命令和行为，只增加 story-score 命令；
3. 放入 novel_score_story.py 和测试；
4. 运行语法检查与评分器单元测试；
5. 生成完整 ZIP 工件。

完成后在 Actions -> Build full v8.9.21 integrated director pack -> Artifacts 下载完整包。
