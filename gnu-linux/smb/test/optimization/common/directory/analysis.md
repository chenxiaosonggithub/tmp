# 目录枚举原型的代码依据

* [ksmbd 固定后缀匹配](../../ksmbd-literal-suffix/history/prototype/analysis.md)
* [CIFS 缓存目录续读](../../cifs-cached-readdir/history/prototype/analysis.md)

两个优化均未改变 SMB 的读写传输、加密、工作队列或启动状态机。测试使用专用 QEMU、单连接、重复热目录。没有测冷盘、物理网络、多用户并发、租约中断压力或大文件 READ/WRITE。
