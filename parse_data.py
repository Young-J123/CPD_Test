import re

def parse_file(filename):
    with open(filename, 'r', encoding='utf-8') as file:
        content = file.read()
    
    content = content.split("================================================================================")[1]

    # 分割不同的消息块
    blocks = content.split('--------------------------------------------------------------------------------')
    block_index = 0
    print("blocks len = ", len(blocks))
    block_dicts = []
    group_list = []
    s_2_e_list = []
    flag = 0
    for block in blocks:
        block_index += 1
        block = block.strip()
        if not block:
            continue
        
        if "CPD start cmd" in block :
            flag = 1

        if ("CPD stop cmd" in block or block_index == len(blocks) - 1 or "CPD STOP" in block) and flag == 1:
            flag = 0
            s_2_e_list.append(block_dicts)
            block_dicts = []
        # 检查是否是有效的CAN消息块
        if '时间戳:' not in block or '原始数据:' not in block or flag == 0 or 'CPD start cmd' in block or 'ASCII数据: ....[BLE]' in block:
            continue
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 4:
            continue

        # 解析时间戳和ID
        timestamp_match = re.search(r'时间戳:\s*([\d.]+),\s*ID:\s*(\d+)', lines[0])
        if not timestamp_match:
            continue
        timestamp = float(timestamp_match.group(1))
        msg_id = int(timestamp_match.group(2))
        
        # 解析方向
        direction_match = re.search(r'方向:\s*(Rx|Tx)', lines[1])
        direction = direction_match.group(1) if direction_match else ''
        
        # 解析原始数据
        raw_data_match = re.search(r'原始数据:\s*(.+)$', lines[2])
        raw_data = raw_data_match.group(1) if raw_data_match else ''
        
        # 解析ASCII数据
        ascii_data = lines[3].replace('ASCII数据:', '').strip()
        
        # 检查是否是CIR数据
        is_cir0 = raw_data.startswith('43 49 52 30') or ascii_data.startswith('CIR0')
        is_cir1 = raw_data.startswith('43 49 52 31') or ascii_data.startswith('CIR1')
        is_cir2 = raw_data.startswith('43 49 52 32') or ascii_data.startswith('CIR2')
        
        block_dict = {
            'timestamp': timestamp,
            'id': msg_id,
            'direction': direction,
            'raw_data': raw_data,
            'ascii_data': ascii_data,
            'is_cir0': is_cir0,
            'is_cir1': is_cir1,
            'is_cir2': is_cir2,
        }
        block_dicts.append(block_dict)


    for block_dicts_temp in s_2_e_list:
        group_temp_list = []
        # 每3条记录合并为一个组
        for i in range(0, len(block_dicts_temp), 5):
            group_blocks = block_dicts_temp[i:i+5]
            if len(group_blocks) < 5:
                continue

            combined = {}
            # 提取非CIR数据
            for idx, block in enumerate(group_blocks):
                if not block['is_cir0'] and not block['is_cir1'] and not block['is_cir2']:
                    data_str = block['ascii_data']
                    # 提取 state, amp_b, phs_b
                    if 'state' in data_str and 'amp_b' in data_str and 'phs_b' in data_str:
                        state_match = re.search(r'state\s*=\s*(\d+)', data_str)
                        amp_b_match = re.search(r'amp_b\s*=\s*([\d.]+)', data_str)
                        phs_b_match = re.search(r'phs_b\s*=\s*([\d.]+)', data_str)
                        if state_match:
                            combined['state'] = int(state_match.group(1))
                        if amp_b_match:
                            combined['amp_b'] = float(amp_b_match.group(1))
                        if phs_b_match:
                            combined['phs_b'] = float(phs_b_match.group(1))
                    # 提取 fps, motion, cir_a8
                    elif 'fps' in data_str and 'motion' in data_str and 'fft_wei' in data_str:
                        fps_match = re.search(r'fps\s*=\s*(\d+)', data_str)
                        motion_match = re.search(r'motion\s*=\s*([\d.]+)', data_str)
                        fft_wei_match = re.search(r'cir_a8\s*=\s*(-?\d+(?:\.\d+)?)', data_str)
                        if fps_match:
                            combined['fps'] = int(fps_match.group(1))
                        if motion_match:
                            combined['motion'] = float(motion_match.group(1))
                        if fft_wei_match:
                            combined['fft_wei'] = float(fft_wei_match.group(1))
            
            # 提取CIR原始数据
            cir_data = [block['raw_data'] for block in group_blocks if block['is_cir0']]
            combined['cir_raw0'] = cir_data
            cir_data = [block['raw_data'] for block in group_blocks if block['is_cir1']]
            combined['cir_raw1'] = cir_data
            cir_data = [block['raw_data'] for block in group_blocks if block['is_cir2']]
            combined['cir_raw2'] = cir_data
            group_temp_list.append(combined)
        group_list.append(group_temp_list)
    return group_list

# # 示例使用
# if __name__ == "__main__":
#     parsed_data = parse_file('第三排左侧安全座椅正向未检测到儿童(1)_ID495.txt')
#     print(parsed_data[0][0])