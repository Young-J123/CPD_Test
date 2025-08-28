# This is a sample Python script.
from pathlib import Path

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QProgressBar, QComboBox, QMessageBox,
                             QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QPlainTextEdit, QLineEdit, QFileDialog)
from PyQt5.QtCore import QThread, pyqtSignal, QObject, QTimer, QWaitCondition, QMutex, Qt
import sys
from test import *
from parse_data import *
from device_management import *
import threading
import os

# # 设备初始化
# DevHandles, CAN1, CAN2 = canfd_init()
# CanMsgBuffer = (CANFD_MSG * 1024000)()
#
# handle, zcanlib, chn_handle = zlgcan_init()
# deviceType = "ZLGCAN"
# ret = init_device(deviceType)
# print(ret)

class sendDataThread(threading.Thread):
    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()
        # self._target = target
        # self._args = args
        # self._kwargs = kwargs if kwargs is not None else {}
        self._idle_event = threading.Event()  # 用于阻塞线程
        self._task = None

    def assign_task(self, task):
        self._task = task
        self._idle_event.set()  # 唤醒线程执行任务

    def stop(self):
        self._stop_event.set()
        self._idle_event.set()  # 确保线程能退出

    def stopped(self):
        return self._stop_event.is_set()

    def run(self):
        while not self._stop_event.is_set():
            self._idle_event.wait()  # 空闲时阻塞，直到被唤醒
            if self._task:
                self._task()  # 执行任务
                self._task = None
                self._idle_event.clear()  # 恢复空闲状态


class upDataThread(QThread):
    text_updated = pyqtSignal(str)  # 定义信号

    def __init__(self):
        super().__init__()
        self._cond = QWaitCondition()
        self._mutex = QMutex()
        self._task = None
        self._stopped = False

    def run(self):
        while not self._stopped:
            self._mutex.lock()
            if not self._task:
                self._cond.wait(self._mutex)  # 阻塞直到被唤醒
            if self._task:
                self._task()
                self._task = None
            self._mutex.unlock()

    def assign_task(self, task):
        self._mutex.lock()
        self._task = task
        self._cond.wakeOne()  # 唤醒线程
        self._mutex.unlock()

    def stop(self):
        self._mutex.lock()
        self._stopped = True
        self._cond.wakeOne()
        self._mutex.unlock()


def nm_frame_send():
    data = [0x00 , 0x40, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00]
    CAN_SendMsg(0x500, 8, data, 1, 100)
    # send_nm_msg(DevHandles, CAN1, 0x500)

def cir_frame_send(ID, CirData):
    Data = bytearray(64)
    if CirData:  # 如果 CirData 不是空列表
        hex_list = CirData[0].split()
        number_list = [int(x, 16) for x in hex_list]
        for i in range(0, 64):
            Data[i] = number_list[i]
        if Data[3] == 0x30:
            Data[0] = 0x3B
            Data[1] = 0x00
            Data[2] = 0x00
            Data[3] = 0x90
        elif Data[3] == 0x31:
            Data[0] = 0x3B
            Data[1] = 0x00
            Data[2] = 0x00
            Data[3] = 0x54
        elif Data[3] == 0x32:
            Data[0] = 0x2B
            Data[1] = 0x00
            Data[2] = 0x00
            Data[3] = 0x18
        CAN_SendMsg(ID, 64, Data, 1, 100)
    else:
        print("错误：CirData 是空的！")
        return None

class MainWindow(QMainWindow):
    def __init__(self):
        super(MainWindow, self).__init__()
        self.parsed_data = None
        self.parsed_data_finish = None
        # self.setupUi(self)
        self.setWindowTitle("CPD Test")
        self.setGeometry(100, 100, 1000, 600)
        # 创建主窗口的中央部件和布局
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout()
        central_widget.setLayout(main_layout)

        # 左侧控制面板（垂直布局）
        left_panel = QWidget()
        left_layout = QVBoxLayout()
        left_panel.setLayout(left_layout)

        # 增加设备选择
        device_select_panel = QWidget()
        device_select_layout = QHBoxLayout()
        device_select_panel.setLayout(device_select_layout)

        # 创建下拉框
        self.combo_box = QComboBox()
        # 添加选项
        self.combo_box.addItem("SRF", "492")  # 第一个参数是显示文本，第二个是关联数据
        self.combo_box.addItem("SRR", "495")

        self.device_combo = QComboBox()
        self.device_combo.addItems(["ZLGCAN", "TOOMOSS"])
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self.connect_device)
        left_layout.addWidget(QLabel("Select Test Device And Test Target:"))
        device_select_layout.addWidget(self.device_combo)
        device_select_layout.addWidget(self.connect_btn)
        device_select_layout.addWidget(self.combo_box)
        left_layout.addWidget(device_select_panel)

        self.label_SelectPath = QLabel("Select Data Parse Path:")
        left_layout.addWidget(self.label_SelectPath)

        left_sub_panel0 = QWidget()
        left_sub_layout0 = QHBoxLayout()
        left_sub_panel0.setLayout(left_sub_layout0)

        self.lineEdit_DataPath = QLineEdit()
        self.pushButton_SelectPath = QPushButton("Select Path")
        self.pushButton_SelectPath.clicked.connect(self.selectDataPath)  # type: ignore
        left_sub_layout0.addWidget(self.lineEdit_DataPath)
        # left_sub_layout0.addWidget(self.combo_box)
        left_sub_layout0.addWidget(self.pushButton_SelectPath)
        left_layout.addWidget(left_sub_panel0)

        self.label_SelectFile = QLabel("Select Test File:")
        left_layout.addWidget(self.label_SelectFile)
        left_sub_panel1 = QWidget()
        left_sub_layout1 = QHBoxLayout()
        left_sub_panel1.setLayout(left_sub_layout1)
        self.lineEdit_FilePath = QLineEdit()
        self.pushButton_SelectFile = QPushButton("Select File")
        self.pushButton_SelectFile.clicked.connect(self.selectTestFile)  # type: ignore
        left_sub_layout1.addWidget(self.lineEdit_FilePath)
        left_sub_layout1.addWidget(self.pushButton_SelectFile)
        left_layout.addWidget(left_sub_panel1)

        left_sub_panel2 = QWidget()
        left_sub_layout2 = QHBoxLayout()
        left_sub_panel2.setLayout(left_sub_layout2)
        self.pushButton_StartTest = QPushButton("StartTest")
        self.pushButton_StopTest = QPushButton("StopTest")
        self.pushButton_StartTest.clicked.connect(self.startTest)  # type: ignore
        self.pushButton_StopTest.clicked.connect(self.stopTest)  # type: ignore
        self.pushButton_ParseData = QPushButton("ParseData")
        self.pushButton_ParseData.clicked.connect(self.parseData)  # type: ignore
        left_sub_layout2.addWidget(self.pushButton_ParseData)
        left_sub_layout2.addWidget(self.pushButton_StartTest)
        left_sub_layout2.addWidget(self.pushButton_StopTest)
        left_layout.addWidget(left_sub_panel2)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setFormat("%p%")  # 显示百分比
        self.progress_bar.setAlignment(Qt.AlignCenter)
        self.ProgressStartFlag = 0
        left_layout.addWidget(self.progress_bar)

        left_layout.addWidget(QLabel("Test Result Show:"))
        self.plainTextEdit_Result = QPlainTextEdit()
        left_layout.addWidget(self.plainTextEdit_Result)

        # 右侧日志区域
        right_panel = QWidget()
        right_layout = QVBoxLayout()
        right_panel.setLayout(right_layout)

        self.label_ResultShow = QLabel("Test Log Show:")
        self.plainTextEdit_ResultShow = QPlainTextEdit()
        right_layout.addWidget(self.label_ResultShow)
        right_layout.addWidget(self.plainTextEdit_ResultShow)

        main_layout.addWidget(left_panel, stretch=5)
        main_layout.addWidget(right_panel, stretch=6)

        # 定时器
        self.timer1 = QTimer(self)
        self.timer1.timeout.connect(self.Task1)
        self.timer2 = QTimer(self)
        self.timer2.timeout.connect(self.Task2)
        self.timer3 = QTimer(self)
        self.timer3.timeout.connect(self.Task3)

        self.nm_timer = QTimer()
        self.nm_timer.timeout.connect(nm_frame_send)
        self.nm_timer.start(640)

        self.sampleNumSub = 0
        self.sampleNum = None
        self.testNumSub = 0
        self.testNum = None
        self.breathCnt = 0
        self.motionCnt = 0
        self.detectionCnt = 0
        self.notDetectedCnt = 0

        self.upData_thread = upDataThread()
        self.upData_thread.start()
        self.nextTestFlag = 0

        self.sendData_thread = sendDataThread()
        self.sendData_thread.start()

    def closeEvent(self, event):
        # 停止线程
        self.sendData_thread.stop()
        self.sendData_thread.join()
        self.upData_thread.stop()
        event.accept()  # 允许关闭窗口

    def Task3(self):
        self.sendData_thread.assign_task(self.update_progress())

    def Task1(self):
        self.sendData_thread.assign_task(self.send_data())

    def Task2(self):
        if self.nextTestFlag == 1:
            self.plainTextEdit_ResultShow.appendPlainText(f"第{self.testNumSub}次测试开始：")
            self.nextTestFlag = 0
            self.progress_bar.setValue(0)
        if self.nextTestFlag == 2:
            self.plainTextEdit_ResultShow.appendPlainText(f"第{self.testNumSub - 1}次测试结束：")
            self.nextTestFlag = 0
            self.progress_bar.setValue(100)
            if self.breathCnt >= 5 or self.motionCnt >= 10:
                self.plainTextEdit_Result.appendPlainText(
                    f"第 {self.testNumSub - 1} 次CPD测试检测到 {self.breathCnt} 次呼吸，{self.motionCnt} 次运动，满足活体上报条件")
                self.detectionCnt += 1
            else:
                self.plainTextEdit_Result.appendPlainText(
                    f"第 {self.testNumSub - 1} 次CPD测试检测到 {self.breathCnt} 次呼吸，{self.motionCnt} 次运动，不满足活体上报条件")
                self.notDetectedCnt += 1
            if self.testNumSub == self.testNum:
                self.plainTextEdit_Result.appendPlainText(
                    f"本次测试执行CPD活体检测{self.testNum}次，其中检出活体 {self.detectionCnt} 次，未检出活体{self.notDetectedCnt} 次")
        self.upData_thread.assign_task(self.update_data())

    def connect_device(self):
        deviceType = self.device_combo.currentText()
        ret = init_device(deviceType)
        self.plainTextEdit_ResultShow.appendPlainText(ret)
    def send_data(self):
        if self.testNumSub < self.testNum:
            if self.sampleNumSub == 0:
                cmd = 0x09
                self.nextTestFlag = 1
                self.breathCnt = 0
                self.motionCnt = 0
                data = [0x00, 0x02, 0x00, cmd, 0x00, 0x00, 0x00, 0x00]
                CAN_SendMsg(0x296, 8, data, 1, 100)
                # send_cmd_msg(DevHandles, CAN1, 0x296, cmd)
                time.sleep(1)
            self.sampleNum = len(self.parsed_data[self.testNumSub])
            # print(f"第{self.testNumSub}次测试的样本数量：", len(self.parsed_data[self.testNumSub]))
            # print(f"第{self.testNumSub}次测试的第{self.sampleNumSub}个样本数据：")
            if self.sampleNumSub < self.sampleNum:
                # print(self.parsed_data[self.testNumSub][self.sampleNumSub]["cir_raw"])
                cir_frame_send(0x781, self.parsed_data[self.testNumSub][self.sampleNumSub]["cir_raw0"])
                time.sleep(0.005)
                cir_frame_send(0x781, self.parsed_data[self.testNumSub][self.sampleNumSub]["cir_raw1"])
                time.sleep(0.005)
                cir_frame_send(0x781, self.parsed_data[self.testNumSub][self.sampleNumSub]["cir_raw2"])
                time.sleep(0.005)
                self.sampleNumSub += 1
                self.progress_bar.setValue(int(100.0 * self.sampleNumSub / self.sampleNum))
            else:
                cmd = 0x12
                self.nextTestFlag = 2
                data = [0x00, 0x02, 0x00, cmd, 0x00, 0x00, 0x00, 0x00]
                CAN_SendMsg(0x296, 8, data, 1, 100)
                # send_cmd_msg(DevHandles, CAN1, 0x296, cmd)
                time.sleep(1)
                self.testNumSub += 1
                self.sampleNumSub = 0
        else:
            pass

    # 数据更新
    def update_data(self):
        # CanNum = read_msg(DevHandles, CAN1, CanMsgBuffer)
        CanNum = CAN_GetMsg()
        CanID = int(self.combo_box.currentData(), 16)
        if CanNum > 0:
            for i in range(0, CanNum):
                # 检出结果报文
                if DevicePara.CanMsgBuffer[i].ID == CanID:
                    data = DevicePara.CanMsgBuffer[i].Data[0:64]
                    # print(data)
                    hex_list = [hex(x) for x in data]
                    ascii_str = hex_to_ascii(hex_list)
                    # print(ascii_str[4:13])
                    if ascii_str[4:13] == "[UWB] CPD":
                        self.plainTextEdit_ResultShow.appendPlainText(ascii_str)
                        if ascii_str[18:26] == "state= 1":
                            self.breathCnt += 1
                        if ascii_str[18:26] == "state= 4":
                            self.motionCnt += 1

    def startTest(self):
        if DevicePara.device_type is not None:
            self.plainTextEdit_ResultShow.clear()
            self.testNumSub = 0
            file_path = self.lineEdit_FilePath.text()
            file_name = os.path.basename(file_path)
            # print("选中的文件:", file_name)
            self.plainTextEdit_Result.appendPlainText(
                f"测试文件:{file_name}")
            self.parsed_data = parse_file(file_path)
            self.testNum = len(self.parsed_data)
            print("CPD测试次数", self.testNum)
            self.testNumSub = 0
            self.sampleNumSub = 0
            self.breathCnt = 0
            self.motionCnt = 0
            self.detectionCnt = 0
            self.notDetectedCnt = 0
            self.nextTestFlag = 0
            # self.sendData_thread = ReDefineThread(target=self.send_data())
            # self.sendData_thread.setDaemon(True)
            # self.sendData_thread.start()
            self.timer1.start(100)
            self.timer2.start(100)
        else:
            self.plainTextEdit_ResultShow.appendPlainText(f"请连接设备...")

    def stopTest(self):
        self.timer1.stop()
        self.timer2.stop()
        data = [0x00, 0x02, 0x00, 0x12, 0x00, 0x00, 0x00, 0x00]
        CAN_SendMsg(0x296, 8, data, 1, 100)
        # send_cmd_msg(DevHandles, CAN1, 0x296, 0x12)
        self.sendData_thread.stop()
        self.sendData_thread.join()
        self.upData_thread.stop()

    def selectDataPath(self):
        # 创建选择对话框
        msg_box = QMessageBox()
        msg_box.setWindowTitle("选择目录类型")
        msg_box.setText("您想要选择文件还是目录？")
        msg_box.setStandardButtons(QMessageBox.Open | QMessageBox.Save | QMessageBox.Cancel)
        msg_box.button(QMessageBox.Open).setText("选择文件")
        msg_box.button(QMessageBox.Save).setText("选择目录")
        result = msg_box.exec_()

        if result == QMessageBox.Save:  # 选择文件夹
            data_path = QFileDialog.getExistingDirectory(
                parent=self,  # 父窗口（None表示无父窗口）
                caption="选择解析数据路径",  # 对话框标题
                directory="",  # 默认打开的目录（空字符串表示当前目录）
                # filter="asc文件 (*.asc);;所有文件 (*)"  # 文件过滤器
            )
            if data_path:
                self.plainTextEdit_ResultShow.appendPlainText(f"选中的路径:{data_path}")
            if data_path:
                self.lineEdit_DataPath.setText(data_path)
        elif result == QMessageBox.Open:
            file_path, _ = QFileDialog.getOpenFileName(
                self,  # 父窗口（None 表示无父窗口）
                "选择文件",  # 对话框标题
                "",  # 默认打开的目录（空字符串表示当前目录）
                # "所有文件 (*);;文本文件 (*.txt);;Python 文件 (*.py)"  # 文件过滤器
                filter = "asc文件 (*.asc);;"  # 文件过滤器
            )
            if file_path:  # 确保用户没有取消选择
                # file_name = os.path.basename(file_path)
                self.lineEdit_DataPath.setText(file_path)
                self.plainTextEdit_ResultShow.appendPlainText(f"选中的文件:{file_path}")
        else:
            pass


    def parseData(self):
        # self.Task3()
        # self.timer3.start(100)
        DataPath = self.lineEdit_DataPath.text()
        path = Path(DataPath)
        # 获取当前选中的文本
        # text = self.combo_box.currentText()
        # 获取关联的数据
        self.plainTextEdit_ResultShow.appendPlainText(f"数据解析中......")
        data = self.combo_box.currentData()
        # self.progress_bar.setValue(50)
        if path.exists():
            if path.is_dir():
                # 创建选择对话框
                msg_box1 = QMessageBox()
                msg_box1.setWindowTitle("选择生成文件类型")
                msg_box1.setText("您想要将生成的数据合并成一个文件还是单独存放？")
                msg_box1.setStandardButtons(QMessageBox.Open | QMessageBox.Save | QMessageBox.Cancel)
                msg_box1.button(QMessageBox.Open).setText("separate")
                msg_box1.button(QMessageBox.Save).setText("combined")
                result = msg_box1.exec_()
                if result == QMessageBox.Save:  # combined
                    process_asc_files(DataPath, can_id=data, output_format='combined')
                elif result == QMessageBox.Open:  # separate
                    process_asc_files(DataPath, can_id=data, output_format='separate')
                else:
                    pass

            else:
                process_asc_file(DataPath, can_id=data)
        self.plainTextEdit_ResultShow.appendPlainText(f"数据解析完成")
        # self.progress_bar.setValue(100)

    def selectTestFile(self):
        # 解析txt文件，获取CAN报文数据
        file_path, _ = QFileDialog.getOpenFileName(
            self,  # 父窗口（None 表示无父窗口）
            "选择文件",  # 对话框标题
            "",  # 默认打开的目录（空字符串表示当前目录）
            "所有文件 (*);;文本文件 (*.txt);;Python 文件 (*.py)"  # 文件过滤器
        )
        if file_path:  # 确保用户没有取消选择
            # file_name = os.path.basename(file_path)
            self.lineEdit_FilePath.setText(file_path)
            self.plainTextEdit_ResultShow.appendPlainText(f"选中的测试文件:{file_path}")

    def update_progress(self):
        current = self.progress_bar.value()
        if current < 100:
            self.progress_bar.setValue(current + 10)
            # 1秒后再次更新
            # QTimer.singleShot(1000, self)


# Press the green button in the gutter to run the script.
if __name__ == '__main__':
    app = QApplication(sys.argv)
    main_window = MainWindow()
    main_window.show()
    sys.exit(app.exec_())

# See PyCharm help at https://www.jetbrains.com/help/pycharm/
