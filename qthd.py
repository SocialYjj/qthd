import os
import pandas as pd
import numpy as np
import math
import matplotlib.pyplot as plt
import time


# 脚本所在目录：输入输出均相对本文件定位, 从任意工作目录运行都能正确找到文件
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 系统基准值（IEEE 33 节点配电网）
S_BASE_MVA = 10.0   # 基准功率（MVA）
V_BASE_KV = 12.66   # 基准电压（kV, 线电压）


# 设置matplotlib字体
plt.rcParams['font.family'] = 'sans-serif'  # 中文:宋体
plt.rcParams['font.sans-serif'] = ['SimSun', 'Times New Roman']  # 英文:Times New Roman
plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示异常


def get_row_number1(J: int, S: np.ndarray):  # 查找以节点 J 为末节点的支路在支路矩阵 S 中的行索引
    condition = (S[:, 1] == J)  # 布尔查找, 判断支路矩阵 S 的第二列是否等于节点 J
    return np.where(condition)[0]  # 返回索引数组


def get_row_number2(I: int, J: int, S: np.ndarray): # 查找以节点 I 和 J 为始末节点的支路在支路矩阵 S 中的行索引
    condition = (S[:, 0] == I) & (S[:, 1] == J) # 布尔查找, 判断支路矩阵 S 的第一列是否等于节点 I 且第二列是否等于节点 J
    return np.where(condition)[0] # 返回索引数组


def get_row_number3(I: int, S: np.ndarray): # 查找所有以节点 I 为始节点的支路在支路矩阵 S 中的行索引
    condition = (S[:, 0] == I) # 布尔查找, 判断支路矩阵 S 的第一列是否等于节点 I
    return np.where(condition)[0] # 返回索引数组


def load_and_prepare_data(): # 加载数据并准备数据
    Z_base_ohm = (V_BASE_KV * V_BASE_KV) / S_BASE_MVA # 基准阻抗（Ω）

    bus_df = pd.read_csv(os.path.join(BASE_DIR, 'mpc_bus_data.csv')) # 读取节点数据
    branch_df = pd.read_csv(os.path.join(BASE_DIR, 'mpc_branch_data.csv')) # 读取支路数据
    branch_df = branch_df[branch_df['status'] == 1].copy() # 只保留状态为1的支路, 即主支路

    bus_df = bus_df.sort_values('bus_i').reset_index(drop=True) # 按节点编号排序
    load_information = bus_df[['bus_i', 'Pd', 'Qd']].to_numpy(dtype=float) # 转换为numpy数组, 即节点负荷信息
    load_information[:, 1] = load_information[:, 1] / S_BASE_MVA # 有功负荷归一化, 标幺值（MW -> p.u.）
    load_information[:, 2] = load_information[:, 2] / S_BASE_MVA # 无功负荷归一化, 标幺值（MVar -> p.u.）

    branch_df = branch_df[['fbus', 'tbus', 'r', 'x']].copy() # 支路矩阵, 包含首末节点, 电阻, 电抗
    branch_df['r'] = branch_df['r'] / Z_base_ohm # 电阻归一化, 标幺值（Ω -> p.u.）
    branch_df['x'] = branch_df['x'] / Z_base_ohm # 电抗归一化, 标幺值（Ω -> p.u.）
    branch_matrix = branch_df.to_numpy(dtype=float) # 支路矩阵转换为numpy数组

    return load_information, branch_matrix


def identify_leaf_nodes_and_init_Sij_end(load_information: np.ndarray,branch_matrix: np.ndarray): # 识别叶节点并初始化Sij_end
    node_count = int(max(np.max(branch_matrix[:, 0]), np.max(branch_matrix[:, 1]))) # 节点数

    V = np.full(node_count, 0.95, dtype=float) # 初始化电压, 标幺值
    V[0] = 1.0 # 首节点电压为1.0
    angle = np.zeros(node_count, dtype=float) # 初始化相角

    Sij_with_indicator = np.zeros((len(branch_matrix), 5), dtype=float) # 初始化Sij_with_indicator, 5列, 依次为始节点, 末节点, 有功, 无功, 标志位
    Sij_with_indicator[:, 0:2] = branch_matrix[:, 0:2] # 复制首末节点信息

    Sij_end = np.zeros((len(branch_matrix), 4), dtype=float) # 初始化Sij_end, 4列, 依次为始节点, 末节点, 有功, 无功
    Sij_end[:, 0:2] = branch_matrix[:, 0:2] # 复制首末节点信息

    leaf_nodes = [] # 叶节点列表
    for I in range(1, node_count + 1): # 遍历所有节点
        if len(get_row_number3(I, branch_matrix)) == 0: # 如果节点I没有子节点
            leaf_nodes.append(I) # 将节点I添加到叶节点列表

    for J in leaf_nodes:
        P_load = load_information[J - 1][1] # 节点J的有功负荷
        Q_load = load_information[J - 1][2] # 节点J的无功负荷
        bidx_array = get_row_number1(J, branch_matrix)  # 接收数组
        if len(bidx_array) > 0:  # 检查数组是否为空
            bidx = int(bidx_array[0])  # 取出第一个元素作为索引
            Sij_end[bidx][2] = P_load # 更新Sij_end的有功
            Sij_end[bidx][3] = Q_load # 更新Sij_end的无功

    return leaf_nodes, Sij_end, Sij_with_indicator, V, angle # 返回叶节点, Sij_end, Sij_with_indicator, V, angle


def backward_sweep(branch_matrix: np.ndarray,load_information: np.ndarray,leaf_nodes: list,Sij_end: np.ndarray,Sij_with_indicator: np.ndarray,V: np.ndarray): # 后推过程
    Sij_with_indicator[:, 4] = 0 # 初始化Sij_with_indicator的第四列, 都为 0

    current_leaf_nodes = list(leaf_nodes) # 当前叶节点列表
    crossroads_nodes = [] # 交叉节点列表

    def can_process_crossroad(node: int) -> bool:
        for bidx in get_row_number3(node, branch_matrix): # 遍历以节点node为始节点的支路
            if Sij_with_indicator[bidx, 4] == 0: # 如果支路bidx的第四列不为0
                return False # 返回False
        return True # 返回True

    def process_crossroad_node(node: int):
        load = load_information[int(node - 1)] # 获取节点node的负荷信息
        P_load, Q_load = load[1], load[2] # 获取节点node的有功负荷和无功负荷
        Pij_sum = 0.0 # 初始化Pij_sum
        Qij_sum = 0.0 # 初始化Qij_sum
        for bidx in get_row_number3(node, branch_matrix): # 遍历以节点node为始节点的支路
            Pij_sum += Sij_with_indicator[bidx][2] # 累加支路bidx的有功
            Qij_sum += Sij_with_indicator[bidx][3] # 累加支路bidx的无功
        Pij_sum += P_load # 累加节点node的有功负荷
        Qij_sum += Q_load # 累加节点node的无功负荷
        parent_bidx_array = get_row_number1(node, branch_matrix)  # 接收数组
        if len(parent_bidx_array) > 0:  # 检查数组是否为空
            parent_bidx = int(parent_bidx_array[0])  # 取出第一个元素作为索引, 即父节点
            Sij_end[parent_bidx][2] = Pij_sum # 更新父节点的有功
            Sij_end[parent_bidx][3] = Qij_sum # 更新父节点的无功
            return True # 返回True
        return False # 返回False

    def process_leaf_node(leaf_node: int):
        current_node = leaf_node # 当前节点
        while True:
            bidx_array = get_row_number1(current_node, branch_matrix)  # 接收数组
            if len(bidx_array) == 0:  # 检查数组是否为空, 即当前节点没有子节点
                break
            bidx = int(bidx_array[0])  # 取出第一个元素作为索引, 即子节点
            if Sij_with_indicator[bidx, 4] == 1: # 如果支路bidx的第四列为1, 即已处理
                break
            branch = branch_matrix[bidx] # 获取支路bidx的信息
            from_node = int(branch[0]) # 获取支路bidx的始节点
            to_node = int(branch[1]) # 获取支路bidx的末节点
            r = branch[2] # 获取支路bidx的电阻
            x = branch[3] # 获取支路bidx的电抗
            P_end = Sij_end[bidx][2] # 获取支路bidx的末端有功
            Q_end = Sij_end[bidx][3] # 获取支路bidx的末端无功
            Vj = max(V[to_node - 1], 1e-6) # 获取支路bidx的末端电压
            S2_over_V2 = (P_end * P_end + Q_end * Q_end) / (Vj * Vj) # 计算支路bidx的末端功率
            P_loss = S2_over_V2 * r # 计算支路bidx的电阻消耗的有功
            Q_loss = S2_over_V2 * x # 计算支路bidx的电抗消耗的无功
            Pij = P_end + P_loss # 计算支路bidx的首端有功
            Qij = Q_end + Q_loss # 计算支路bidx的首端无功
            Sij_with_indicator[bidx][2] = Pij # 更新支路bidx的首端有功
            Sij_with_indicator[bidx][3] = Qij # 更新支路bidx的首端无功
            Sij_with_indicator[bidx, 4] = 1 # 更新支路bidx的第四列, 即已处理
            child_branches = get_row_number3(from_node, branch_matrix) # 获取以from_node为始节点的支路
            if len(child_branches) > 1: # 如果from_node有多个子节点
                if from_node not in crossroads_nodes: # 如果from_node不在交叉节点列表中
                    crossroads_nodes.append(from_node) # 将from_node添加到交叉节点列表
                break # 退出循环
            else:
                parent_idx_array = get_row_number1(from_node, branch_matrix)  # 接收数组, 即父节点
                if len(parent_idx_array) == 0:  # 检查数组是否为空, 即from_node没有父节点
                    break # 退出循环
                parent_idx = int(parent_idx_array[0])  # 取出第一个元素作为索引, 即父节点
                Sij_end[parent_idx][2] = Pij + load_information[from_node - 1][1] # 更新父节点的有功
                Sij_end[parent_idx][3] = Qij + load_information[from_node - 1][2] # 更新父节点的无功
                current_node = from_node # 更新当前节点

    while current_leaf_nodes or crossroads_nodes: # 如果当前叶节点列表或交叉节点列表不为空
        while current_leaf_nodes: # 如果当前叶节点列表不为空
            node = current_leaf_nodes.pop(0) # 取出第一个元素作为当前节点
            process_leaf_node(node) # 处理当前节点
        processed = [] # 处理过的节点列表
        for node in list(crossroads_nodes): # 遍历交叉节点列表
            if can_process_crossroad(node): # 如果可以处理交叉节点
                if process_crossroad_node(node): # 如果可以处理交叉节点
                    current_leaf_nodes.append(node) # 将node添加到当前叶节点列表
                processed.append(node) # 将node添加到处理过的节点列表
        for node in processed: # 遍历处理过的节点列表
            crossroads_nodes.remove(node) # 将node从交叉节点列表中删除


def forward_sweep(branch_matrix: np.ndarray, Sij_with_indicator: np.ndarray, V: np.ndarray, angle: np.ndarray): # 前推过程
    V[0] = 1.0 # 更新首节点的电压
    angle[0] = 0.0 # 更新首节点的相角
    Sij_with_indicator[:, 4] = 0 # 初始化Sij_with_indicator的第四列, 都为 0
    nodes_to_process = [1] # 初始化待处理节点列表, 即首节点
    while nodes_to_process: # 如果待处理节点列表不为空
        node = nodes_to_process.pop(0) # 取出第一个元素作为当前节点
        for bidx in get_row_number3(node, branch_matrix):
            if Sij_with_indicator[bidx, 4] == 1: # 如果支路bidx的第四列为1, 即已处理
                continue # 跳过
            branch = branch_matrix[bidx] # 获取支路bidx的信息
            from_node = int(branch[0]) # 获取支路bidx的始节点
            to_node = int(branch[1]) # 获取支路bidx的末节点
            r = branch[2] # 获取支路bidx的电阻
            x = branch[3] # 获取支路bidx的电抗
            Pij = Sij_with_indicator[bidx][2] # 获取支路bidx的首端有功
            Qij = Sij_with_indicator[bidx][3] # 获取支路bidx的首端无功
            Vi = max(V[from_node - 1], 1e-6) # 获取支路bidx的始节点电压
            horizontal = (Pij * r + Qij * x) / Vi # 电压降落的纵向分量
            vertical = (Pij * x - Qij * r) / Vi # 电压降落的横向分量
            denom = max(Vi - horizontal, 1e-8) # 纵向分量限制, 防止除零
            delta_angle = math.atan2(vertical, denom) # 计算电压相角差
            Vj = math.sqrt((Vi - horizontal) ** 2 + vertical ** 2) # 计算末节点电压幅值
            thetaj = angle[from_node - 1] - delta_angle # 计算末节点电压相角
            V[to_node - 1] = Vj # 更新支路bidx的末节点电压
            angle[to_node - 1] = thetaj # 更新支路bidx的末节点相角
            Sij_with_indicator[bidx, 4] = 1 # 更新支路bidx的第四列, 即已处理
            nodes_to_process.append(to_node) # 将支路bidx的末节点添加到待处理节点列表


def check_convergence(V_last: np.ndarray, V_curr: np.ndarray, eps: float) -> bool: # 检查电压是否收敛
    return bool(np.max(np.abs(V_curr - V_last)) < eps) # 检查电压是否收敛


def calculate_losses(Sij_with_indicator: np.ndarray, Sij_end: np.ndarray, S_base_MVA: float): # 计算全网损耗
    # 逐支路损耗 = 首端功率 - 末端功率（标幺值）, 再折算回 MW / MVar
    P_loss_pu = Sij_with_indicator[:, 2] - Sij_end[:, 2] # 各支路的有功损耗, 标幺值
    Q_loss_pu = Sij_with_indicator[:, 3] - Sij_end[:, 3] # 各支路的无功损耗, 标幺值
    return float(np.sum(P_loss_pu) * S_base_MVA), float(np.sum(Q_loss_pu) * S_base_MVA) # 返回总有功损耗（MW）和总无功损耗（MVar）


def solve_power_flow(max_iter: int = 100, eps: float = 1e-8): # 单场景潮流计算（前推回代法）
    load_information, branch_matrix = load_and_prepare_data() # 加载数据
    leaf_nodes, Sij_end, Sij_with_indicator, V, angle = identify_leaf_nodes_and_init_Sij_end(load_information, branch_matrix) # 初始化

    converged = False # 收敛标志
    iter_count = 0 # 迭代次数
    while iter_count < max_iter: # 达到最大迭代次数则退出, 防止死循环
        iter_count += 1 # 累加迭代次数
        V_last = V.copy() # 保存上一次的电压
        backward_sweep(branch_matrix, load_information, leaf_nodes, Sij_end, Sij_with_indicator, V) # 后推：由叶向根累加功率
        forward_sweep(branch_matrix, Sij_with_indicator, V, angle) # 前推：由根向叶更新电压
        if check_convergence(V_last, V, eps): # 如果电压收敛
            converged = True # 置收敛标志
            break # 退出迭代

    return {
        'load_information': load_information,
        'branch_matrix': branch_matrix,
        'V': V,
        'angle': angle,
        'Sij': Sij_with_indicator,
        'Sij_end': Sij_end,
        'iter_count': iter_count,
        'converged': converged
    }


def export_results(res: dict): # 组装潮流结果并导出 Excel 与电压曲线图
    V = res['V'] # 电压幅值, 标幺值
    angle = res['angle'] # 电压相角, 弧度
    branch_matrix = res['branch_matrix'] # 支路矩阵
    Sij = res['Sij'] # 支路首端功率（标幺值）
    Sij_end = res['Sij_end'] # 支路末端功率（标幺值）
    load_information = res['load_information'] # 节点负荷信息

    n_bus = len(V) # 节点数
    n_branch = len(branch_matrix) # 支路数

    # ===== 节点潮流结果 =====
    bus_df = pd.DataFrame({
        'Bus': np.arange(1, n_bus + 1), # 节点编号
        'V_pu': V, # 电压幅值（p.u.）
        'V_kV': V * V_BASE_KV, # 电压幅值（kV）
        'Angle_deg': np.degrees(angle), # 电压相角（度）
        'Pd_MW': load_information[:, 1] * S_BASE_MVA, # 节点有功负荷（MW）
        'Qd_MVar': load_information[:, 2] * S_BASE_MVA # 节点无功负荷（MVar）
    })

    # ===== 支路潮流结果 =====
    branch_rows = [] # 逐支路结果
    for bidx in range(n_branch):
        from_node = int(branch_matrix[bidx, 0]) # 支路首节点
        to_node = int(branch_matrix[bidx, 1]) # 支路末节点
        P_from_pu = Sij[bidx, 2] # 首端有功, 标幺值
        Q_from_pu = Sij[bidx, 3] # 首端无功, 标幺值
        P_to_pu = Sij_end[bidx, 2] # 末端有功, 标幺值
        Q_to_pu = Sij_end[bidx, 3] # 末端无功, 标幺值

        P_from = P_from_pu * S_BASE_MVA # 首端有功（MW）
        Q_from = Q_from_pu * S_BASE_MVA # 首端无功（MVar）
        P_to = P_to_pu * S_BASE_MVA # 末端有功（MW）
        Q_to = Q_to_pu * S_BASE_MVA # 末端无功（MVar）

        S_from = math.hypot(P_from, Q_from) # 首端视在功率（MVA）
        V_from_kV = max(V[from_node - 1], 1e-6) * V_BASE_KV # 首端电压（kV）
        I_from_A = S_from / (math.sqrt(3.0) * V_from_kV) * 1000.0 # 首端电流（A, 三相）

        branch_rows.append({
            'Line': bidx + 1, # 支路编号
            'From': from_node, # 首节点
            'To': to_node, # 末节点
            'P_from_MW': P_from, # 首端有功（MW）
            'Q_from_MVar': Q_from, # 首端无功（MVar）
            'S_from_MVA': S_from, # 首端视在功率（MVA）
            'P_to_MW': P_to, # 末端有功（MW）
            'Q_to_MVar': Q_to, # 末端无功（MVar）
            'P_loss_MW': P_from - P_to, # 有功损耗（MW）
            'Q_loss_MVar': Q_from - Q_to, # 无功损耗（MVar）
            'I_from_A': I_from_A # 首端电流（A）
        })
    branch_df = pd.DataFrame(branch_rows)

    # ===== 全网汇总 =====
    total_P_load = float(np.sum(load_information[:, 1]) * S_BASE_MVA) # 总负荷有功（MW）
    total_Q_load = float(np.sum(load_information[:, 2]) * S_BASE_MVA) # 总负荷无功（MVar）
    total_P_loss, total_Q_loss = calculate_losses(Sij, Sij_end, S_BASE_MVA) # 全网有功/无功损耗
    loss_rate = (total_P_loss / total_P_load) * 100.0 if total_P_load > 0 else 0.0 # 网损率（%）
    min_idx = int(np.argmin(V)) # 最低电压所在行索引
    min_bus = min_idx + 1 # 最低电压节点编号
    min_V_pu = float(V[min_idx]) # 最低电压（p.u.）

    summary_df = pd.DataFrame({
        'Item': [
            '迭代次数',
            '收敛状态',
            '总负荷有功 Pd (MW)',
            '总负荷无功 Qd (MVar)',
            '网络有功损耗 (MW)',
            '网络无功损耗 (MVar)',
            '网损率 (%)',
            '最低电压节点',
            '最低电压 (p.u.)',
            '最低电压 (kV)'
        ],
        'Value': [
            res['iter_count'],
            '收敛' if res['converged'] else '未收敛',
            round(total_P_load, 4),
            round(total_Q_load, 4),
            round(total_P_loss, 4),
            round(total_Q_loss, 4),
            round(loss_rate, 4),
            min_bus,
            round(min_V_pu, 4),
            round(min_V_pu * V_BASE_KV, 4)
        ]
    })

    # ===== 写入 xlsx =====
    xlsx_path = os.path.join(BASE_DIR, 'results.xlsx') # 输出文件路径
    with pd.ExcelWriter(xlsx_path, engine='openpyxl') as writer:
        bus_df.to_excel(writer, sheet_name='Bus', index=False) # 节点表
        branch_df.to_excel(writer, sheet_name='Branch', index=False) # 支路表
        summary_df.to_excel(writer, sheet_name='Summary', index=False) # 汇总表

    # ===== 绘制电压分布曲线 =====
    buses = np.arange(1, n_bus + 1) # 节点编号序列
    plt.figure(figsize=(10, 6))
    plt.plot(buses, V, marker='o', linewidth=2, color='#1f77b4', label='节点电压') # 电压曲线
    plt.axhline(0.9, color='#d62728', linestyle='--', linewidth=1.5, label='电压下限 0.90 p.u.') # 电压下限参考线
    plt.scatter([min_bus], [min_V_pu], s=90, facecolor='none', edgecolor='#d62728', linewidth=1.8, zorder=5) # 标注最低电压点
    plt.annotate(f'最低电压\nBus {min_bus}: {min_V_pu:.4f} p.u.',
                 xy=(min_bus, min_V_pu), xytext=(min_bus + 3.0, min_V_pu - 0.012),
                 arrowprops=dict(arrowstyle='->', color='#d62728', linewidth=1.2),
                 fontsize=11, color='#d62728') # 最低电压点注释
    plt.xlabel('节点编号') # 横轴标签
    plt.ylabel('电压 (p.u.)') # 纵轴标签
    plt.title('IEEE 33 节点配电网潮流计算结果 —— 节点电压分布') # 图标题
    plt.grid(True, alpha=0.3) # 网格
    plt.legend() # 图例
    plt.tight_layout() # 紧凑布局
    fig_path = os.path.join(BASE_DIR, 'voltage_profile.png') # 图片输出路径
    plt.savefig(fig_path, dpi=300) # 保存图片
    plt.close() # 关闭图形

    return xlsx_path, fig_path, summary_df # 返回输出路径与汇总表


if __name__ == "__main__":
    time_start = time.time() # 计时开始
    res = solve_power_flow() # 单场景潮流计算
    xlsx_path, fig_path, summary_df = export_results(res) # 导出结果
    print(f"潮流计算完成：迭代 {res['iter_count']} 次, {'已收敛' if res['converged'] else '未收敛'}") # 打印收敛信息
    print(summary_df.to_string(index=False)) # 打印汇总表
    print(f"结果已写入: {xlsx_path}") # 打印输出路径
    print(f"电压曲线已保存: {fig_path}") # 打印图片路径
    print(f"运行时间: {time.time() - time_start:.3f}秒") # 打印运行时间
