import os
import re
import binascii

def parse_can_messages(file_content, filter_params=None):
    """
    解析ASC文件内容中的CAN报文并根据参数进行筛选
    
    参数:
        file_content (str): ASC文件内容或日志片段
        filter_params (dict, 可选): 包含筛选条件的字典
                                    例如: {'id': '206', 'data_index': 16, 'data_value': '64'}
    
    返回:
        list: 包含符合筛选条件的CAN报文的字典列表
    """
    lines = file_content.strip().split('\n')
    messages = []
    
    for line in lines:
        parts = line.strip().split()
        if len(parts) < 5 or parts[1] != 'CANFD':
            continue
        
        # 基本CAN报文结构
        message = {
            # 'timestamp': float(parts[0]),  # 时间戳
            # 'channel': parts[2],           # 通道
            # 'id': parts[3],                # CAN ID
            # 'direction': parts[4],         # 方向(Rx/Tx)
            # 'flags': parts[5:7],           # 标志位
            # 'dlc': parts[7:10],             # 数据长度代码
            # 'data': parts[10:]              # 数据字段

            'timestamp': float(parts[0]),  # 时间戳
            'channel': parts[2],  # 通道
            'id': parts[4],  # CAN ID
            'direction': parts[3],  # 方向(Rx/Tx)
            'flags': parts[5:7],  # 标志位
            'dlc': parts[7:9],  # 数据长度代码
            'data': parts[9:73]  # 数据字段
        }
        
        # 如果提供了筛选条件，则应用筛选
        if filter_params:
            match = True
            for key, value in filter_params.items():
                if key == 'id' and message['id'] != value:
                    match = False
                    break
                elif key == 'data_index' and key + '_value' in filter_params:
                    # 检查特定索引处的数据是否与指定值匹配
                    idx = int(value)
                    if idx >= len(message['data']) or message['data'][idx] != filter_params[key + '_value']:
                        match = False
                        break
            
            if match:
                messages.append(message)
        else:
            messages.append(message)
    
    return messages


def hex_to_ascii(hex_data):
    """
    将十六进制数据转换为ASCII字符串
    
    参数:
        hex_data (list): 16进制数据列表
    
    返回:
        str: 转换后的ASCII字符串，不可打印字符会被替换为点号
    """
    ascii_chars = []
    for hex_value in hex_data:
        try:
            # 尝试将十六进制值转换为整数
            int_value = int(hex_value, 16)
            # 检查是否为可打印ASCII字符
            if 32 <= int_value <= 126:  # 可打印ASCII范围
                ascii_chars.append(chr(int_value))
            else:
                ascii_chars.append('.')  # 非可打印字符使用点号代替
        except ValueError:
            # 如果转换失败（非十六进制值），保留原值
            ascii_chars.append('?')
    
    return ''.join(ascii_chars)


def process_asc_files(directory_path, output_dir=None, can_id=None, data_index=None, data_value=None,
                      output_format='separate'):
    """
    处理指定目录下的所有.asc文件，提取符合条件的CAN报文，并将数据转换为ASCII

    参数:
        directory_path (str): 包含.asc文件的目录路径
        output_dir (str, 可选): 输出目录路径，默认与input_dir相同
        can_id (str, 可选): 按CAN ID筛选
        data_index (int, 可选): 要检查的数据数组中的索引
        data_value (str, 可选): 指定索引处要匹配的数值
        output_format (str, 可选): 输出格式，'separate'为每个文件生成单独的文本文件，
                                 'combined'将所有结果合并到一个文件中

    返回:
        int: 处理的报文总数
    """
    # 确保目录路径存在
    if not os.path.exists(directory_path):
        print(f"错误: 目录 '{directory_path}' 不存在")
        return 0

    # 设置输出目录
    if output_dir is None:
        output_dir = directory_path
    else:
        os.makedirs(output_dir, exist_ok=True)

    # 获取目录中所有.asc文件
    asc_files = [f for f in os.listdir(directory_path) if f.endswith('.asc')]

    if not asc_files:
        print(f"在目录 '{directory_path}' 中未找到.asc文件")
        return 0

    print(f"找到 {len(asc_files)} 个.asc文件待处理")

    # 设置筛选条件
    filter_params = {}
    if can_id:
        filter_params['id'] = can_id
    if data_index is not None and data_value is not None:
        filter_params['data_index'] = data_index
        filter_params['data_value'] = data_value

    # 筛选条件描述（用于日志和文件名）
    filter_desc = ""
    if can_id:
        filter_desc += f"_ID{can_id}"
    if data_index is not None and data_value is not None:
        filter_desc += f"_IDX{data_index}_VAL{data_value}"

    # 如果选择合并输出
    combined_output = None
    combined_file_path = None
    if output_format == 'combined':
        combined_filename = f"combined_results{filter_desc}.txt"
        combined_file_path = os.path.join(output_dir, combined_filename)
        combined_output = open(combined_file_path, 'w', encoding='utf-8')
        combined_output.write(f"处理目录: {directory_path}\n")
        if filter_params:
            combined_output.write(f"筛选条件: {filter_params}\n")
        combined_output.write("=" * 80 + "\n\n")

    total_messages = 0

    try:
        for asc_file in asc_files:
            asc_path = os.path.join(directory_path, asc_file)

            # 设置输出文件名
            if output_format == 'separate':
                base_name = os.path.splitext(asc_file)[0]
                output_filename = f"{base_name}{filter_desc}.txt"
                output_path = os.path.join(output_dir, output_filename)

            print(f"处理文件: {asc_file}")

            try:
                # 读取.asc文件内容
                with open(asc_path, 'r', errors='ignore') as f:
                    content = f.read()

                # 解析CAN报文
                messages = parse_can_messages(content, filter_params)
                total_messages += len(messages)

                if not messages:
                    print(f"  在文件 {asc_file} 中未找到符合条件的报文")
                    continue

                print(f"  在文件 {asc_file} 中找到 {len(messages)} 条符合条件的报文")

                # 写入结果
                if output_format == 'separate':
                    with open(output_path, 'w', encoding='utf-8') as f:
                        f.write(f"文件: {asc_file}\n")
                        if filter_params:
                            f.write(f"筛选条件: {filter_params}\n")
                        f.write("=" * 80 + "\n\n")

                        for message in messages:
                            write_message_to_file(f, message, asc_file)

                    print(f"  结果已保存到: {output_filename}")

                elif output_format == 'combined' and combined_output:
                    combined_output.write(f"文件: {asc_file}\n")
                    combined_output.write("-" * 80 + "\n")

                    for message in messages:
                        write_message_to_file(combined_output, message, asc_file)

                    combined_output.write("\n")


            except Exception as e:
                error_msg = f"处理文件 {asc_file} 时出错: {str(e)}"
                print(error_msg)
                if output_format == 'combined' and combined_output:
                    combined_output.write(f"{error_msg}\n\n")

            combined_output.write("-" * 80 + "\n")
            combined_output.write(f"CPD STOP\n")
            combined_output.write("-" * 80 + "\n")

        if output_format == 'combined' and combined_output:
            combined_output.write("\n")
            combined_output.write(f"总计处理了 {total_messages} 条符合条件的报文\n")
            print(f"所有结果已合并保存到: {combined_file_path}")

    finally:
        # 确保文件被关闭
        if output_format == 'combined' and combined_output:
            combined_output.close()

    print(f"处理完成，共找到 {total_messages} 条符合条件的报文")
    return total_messages

def process_asc_file(directory_path, output_dir=None, can_id=None, data_index=None, data_value=None):
    """
    处理指定目录下的所有.asc文件，提取符合条件的CAN报文，并将数据转换为ASCII

    参数:
        directory_path (str): 包含.asc文件的目录路径
        output_dir (str, 可选): 输出目录路径，默认与input_dir相同
        can_id (str, 可选): 按CAN ID筛选
        data_index (int, 可选): 要检查的数据数组中的索引
        data_value (str, 可选): 指定索引处要匹配的数值
        output_format (str, 可选): 输出格式，'separate'为每个文件生成单独的文本文件，
                                 'combined'将所有结果合并到一个文件中

    返回:
        int: 处理的报文总数
    """
    # 确保目录路径存在
    global output_path, messages, output_filename
    if not os.path.exists(directory_path) and directory_path.endswith('.asc'):
        print(f"错误: 目录文件 '{directory_path}' 不存在")
        return 0

    # 设置输出目录
    if output_dir is None:
        output_dir = os.path.dirname(directory_path)
    else:
        os.makedirs(output_dir, exist_ok=True)

    # 设置筛选条件
    filter_params = {}
    if can_id:
        filter_params['id'] = can_id
    if data_index is not None and data_value is not None:
        filter_params['data_index'] = data_index
        filter_params['data_value'] = data_value

    # 筛选条件描述（用于日志和文件名）
    filter_desc = ""
    if can_id:
        filter_desc += f"_ID{can_id}"
    if data_index is not None and data_value is not None:
        filter_desc += f"_IDX{data_index}_VAL{data_value}"

    try:
        asc_file = os.path.basename(directory_path)
        asc_path = directory_path
        # 设置输出文件名
        base_name = os.path.splitext(asc_file)[0]
        output_filename = f"{base_name}{filter_desc}.txt"
        output_path = os.path.join(output_dir, output_filename)
        print(f"处理文件: {asc_file}")

        try:
            # 读取.asc文件内容
            with open(asc_path, 'r', errors='ignore') as f:
                content = f.read()

            # 解析CAN报文
            messages = parse_can_messages(content, filter_params)
            if not messages:
                print(f"  在文件 {asc_file} 中未找到符合条件的报文")

            print(f"  在文件 {asc_file} 中找到 {len(messages)} 条符合条件的报文")

            # 写入结果
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(f"文件: {asc_file}\n")
                if filter_params:
                    f.write(f"筛选条件: {filter_params}\n")
                f.write("=" * 80 + "\n\n")

                for message in messages:
                    write_message_to_file(f, message, asc_file)

            print(f"  结果已保存到: {output_filename}")
        except Exception as e:
            error_msg = f"处理文件 {asc_file} 时出错: {str(e)}"
            print(error_msg)
    finally:
        # 确保文件被关闭
        pass
    return messages


def write_message_to_file(file, message, source_file=None):
    """
    将CAN报文写入文件
    
    参数:
        file: 文件对象
        message (dict): CAN报文字典
        source_file (str, 可选): 源文件名，用于合并输出
    """
    # 获取原始的十六进制数据
    hex_data = message['data']
    
    # 转换为ASCII码字符串
    ascii_str = hex_to_ascii(hex_data)
    
    # 写入报文信息
    file.write(f"时间戳: {message['timestamp']}, ID: {message['id']}\n")
    file.write(f"方向: {message['direction']}, DLC: {' '.join(message['dlc'])}\n")
    file.write(f"原始数据: {' '.join(hex_data)}\n")
    file.write(f"ASCII数据: {ascii_str}\n")
    file.write('-' * 80 + '\n')


# 查找连续可打印ASCII字符的函数（对检测文本信息有用）
def find_ascii_strings(hex_data, min_length=3):
    """
    在十六进制数据中查找连续的可打印ASCII字符
    
    参数:
        hex_data (list): 十六进制数据列表
        min_length (int): 最小字符串长度
    
    返回:
        list: 找到的ASCII字符串列表
    """
    # 将十六进制数据转换为字节
    try:
        byte_data = bytearray()
        for hex_value in hex_data:
            try:
                byte_data.append(int(hex_value, 16))
            except ValueError:
                continue
        
        # 将字节转换为ASCII字符串
        ascii_str = byte_data.decode('ascii', errors='ignore')
        
        # 找出所有连续的可打印字符
        strings = []
        current_string = ""
        
        for char in ascii_str:
            if 32 <= ord(char) <= 126:  # 可打印ASCII范围
                current_string += char
            else:
                if len(current_string) >= min_length:
                    strings.append(current_string)
                current_string = ""
        
        # 检查最后一个字符串
        if len(current_string) >= min_length:
            strings.append(current_string)
        
        return strings
    
    except Exception:
        return []

# # 使用示例:
# if __name__ == "__main__":
#     # 示例：处理指定目录下的所有.asc文件
#     process_asc_files(".",can_id="782")
#
#     # 示例：查找CAN数据中的ASCII字符串
#     # ascii_strings = find_ascii_strings_in_can_data("/path/to/your/asc/files")
#     # for can_id, strings in ascii_strings.items():
#     #     print(f"ID {can_id} 包含以下ASCII字符串:")
#     #     for s in strings:
#     #         print(f"  - {s}")
#
#     # 示例：提取所有CAN报文到文本文件
#     # extract_all_can_frames_to_text("/path/to/your/asc/files")
#
#     print("请调用上述函数处理您的.asc文件")