"""Phần tình trạng và kết quả điều chỉnh trên trang định giá chung."""
from __future__ import annotations

from html import escape

import streamlit as st


def amount(value):
    return f'{value:,.2f}'.rstrip('0').rstrip('.').replace(',', '_').replace('.', ',').replace('_', '.')


def money_range(low, high):
    return (amount(low) if abs(low - high) < 1e-8 else f'{amount(low)}–{amount(high)}') + ' triệu đồng'


def _quote(group):
    return st.number_input('Tổng báo giá riêng (triệu đồng)', min_value=0.0, max_value=20000.0,
                           value=None, step=0.1, placeholder='Để trống nếu chưa có báo giá',
                           key=f'condition_{group}_quote',
                           help='Tổng cho toàn bộ số lượng đã chọn. Mức 0 chỉ dùng khi được báo miễn phí.')


def _method(group):
    mode = st.selectbox('Cách tính chi phí', ['Tự ước tính', 'Có báo giá riêng'],
                        key=f'condition_{group}_mode')
    return ('manual', _quote(group)) if mode == 'Có báo giá riêng' else ('auto', None)


def render_condition_inputs(car, catalog, policy):
    st.subheader('Tình trạng xe & sửa chữa')
    st.caption('Xe không có hư hại: để tất cả hạng mục không được chọn, chi phí sửa bằng 0 theo khai báo của bạn.')
    selections = []
    engine_tab, exterior_tab, interior_tab = st.tabs(['Động cơ', 'Ngoại thất', 'Nội thất & điều hòa'])
    with engine_tab:
        if st.checkbox('Lọc gió động cơ cần thay', key='condition_filter_selected'):
            mode, quote = _method('filter')
            verified = False
            if mode == 'auto':
                matches = car['brand'] == 'Toyota' and car['model'] == 'Vios' and car['year'] == 2017 and car['fuel'] == 'Xăng'
                if matches:
                    verified = st.checkbox('Đã đối chiếu đúng mã phụ tùng 17801-0Y040 trên xe',
                                           key='condition_filter_verified')
                    st.caption('Nguồn có giá phụ tùng 0,18 triệu và công thay miễn phí tại cửa hàng.')
                else:
                    st.caption('Danh mục hiện chưa có lọc gió khớp xe này. Có thể nhập báo giá riêng; không dùng giá phụ tùng Toyota cho xe khác.')
            selections.append(dict(group='filter', label='Thay lọc gió động cơ', operation='engine_filter',
                                   mode=mode, quote=quote, part_verified=verified))
        st.markdown('**Dấu hiệu cần kiểm tra**')
        engine_flags = [
            st.checkbox('Rò dầu động cơ', key='condition_oil'),
            st.checkbox('Khó khởi động', key='condition_start'),
            st.checkbox('Cần đại tu động cơ', key='condition_overhaul'),
        ]
        if any(engine_flags):
            st.caption('Cần chẩn đoán để chọn phụ tùng. Một báo giá chung cho nhóm lỗi; không cộng theo số dấu hiệu và không gồm mục lọc gió bên trên.')
            selections.append(dict(group='engine', label='Sửa nhóm lỗi động cơ', mode='manual', quote=_quote('engine')))
    with exterior_tab:
        for group, label, operation, maximum, unit in (
            ('door', 'Cửa xe trầy xước, cần sơn lại', 'paint_door', 4, 'cánh cửa'),
            ('bumper', 'Cản xe trầy xước, cần sơn lại', 'paint_bumper', 2, 'cản'),
        ):
            if st.checkbox(label, key=f'condition_{group}_selected'):
                left, right = st.columns(2)
                with left:
                    quantity = st.selectbox(f'Số {unit} cần sơn', list(range(1, maximum + 1)), key=f'condition_{group}_quantity')
                with right:
                    mode, quote = _method(group)
                selections.append(dict(group=group, label=f'Sơn {quantity} {unit}', operation=operation,
                                       quantity=quantity, mode=mode, quote=quote))
    with interior_tab:
        for group, label, options, units in (
            ('ac', 'Điều hòa cần bảo dưỡng / sửa chữa', ['ac_filter', 'ac_clean', 'ac_gas'], False),
            ('seat', 'Ghế cần phục hồi', ['seat_foam', 'seat_frame'], True),
        ):
            if st.checkbox(label, key=f'condition_{group}_selected'):
                left, right = st.columns(2)
                with left:
                    operation = st.selectbox('Phương án dự kiến', ['unknown'] + options,
                                             format_func=lambda op: 'Chưa rõ phương án sửa' if op == 'unknown' else catalog['operations'][op]['label'],
                                             key=f'condition_{group}_operation')
                    quantity = st.selectbox('Số ghế cần sửa', list(range(1, 8)), key='condition_seat_quantity') if units else 1
                with right:
                    mode, quote = _method(group)
                item_label = catalog['operations'][operation]['label'] if operation in catalog['operations'] else label
                if units:
                    item_label += f' · {quantity} ghế'
                selections.append(dict(group=group, label=item_label, operation=operation, quantity=quantity,
                                       mode=mode, quote=quote))
                st.caption('Chọn đúng phương án đã xác định để tự tính giá tham khảo. Báo giá riêng thay thế toàn bộ giá tự tính của hạng mục.')

    st.markdown('**Lịch sử & thông tin kiểm tra**')
    columns = st.columns(3)
    history = {}
    for column, group, label in zip(columns, ['accident', 'flood', 'owners'], ['Tai nạn', 'Ngập nước', 'Số đời chủ']):
        history[group] = column.selectbox(label, list(policy[group]),
                                          format_func=lambda value, group=group: policy[group][value]['label'],
                                          key=f'condition_history_{group}')
    st.caption('Không khai báo yếu tố nào thì không khấu trừ yếu tố đó; đây là thông tin người dùng khai báo, chưa được kiểm định.')
    with st.expander('Quy tắc khấu trừ lịch sử đang áp dụng'):
        st.caption(policy['note'])
        for group in ('accident', 'flood', 'owners'):
            for entry in policy[group].values():
                if entry['rate']:
                    st.write(f'{entry["label"]}: {amount(entry["rate"] * 100)}% giá gốc.')
        st.caption('Tỷ lệ là giả định ban đầu của dự án. Mức khấu trừ lịch sử và chi phí khắc phục lỗi hiện tại được tách riêng; chỉ áp dụng khi giá gốc chưa trừ các yếu tố này.')
    return dict(repairs=selections, history=history)


def render_condition_result(valuation, repairs, catalog):
    st.subheader('Giá sau điều chỉnh & ngân sách')
    if valuation['base'] is None:
        st.info('Chưa đủ mẫu xe tương đồng để lấy giá trung vị. Hãy nhập giá rao hoặc chọn cấu hình có thêm mẫu; hệ thống không lấy giá AI thay cho trung vị.')
    else:
        st.caption(f'Giá gốc: {money_range(valuation["base"], valuation["base"])} · {valuation["base_source"]}.')
    if valuation['complete']:
        adjusted = money_range(valuation['low'], valuation['high'])
    else:
        adjusted = 'Chưa đủ thông tin để điều chỉnh'
    if valuation['base'] is None:
        budget = 'Cần giá gốc'
    else:
        budget = money_range(valuation['budget_low'], valuation['budget_high'])
    partial = ' · chưa đầy đủ' if repairs['pending'] else ''
    history_cost = 'Chưa có giá gốc' if valuation['history_deduction'] is None else money_range(valuation['history_deduction'], valuation['history_deduction'])
    st.markdown(f'''
    <div class="condition-result">
      <div class="condition-line"><span>Khấu trừ lịch sử · {amount(valuation['rate'] * 100)}%</span><strong>{escape(history_cost)}</strong></div>
      <div class="condition-line"><span>Chi phí sửa chữa tham khảo{partial}</span><strong>{escape(money_range(repairs['low'], repairs['high']))}</strong></div>
      <div class="condition-price"><span>Giá sau điều chỉnh tham khảo</span><strong>{escape(adjusted)}</strong></div>
      <div class="condition-line"><span>{'Tạm tính mua + các mục có giá' if repairs['pending'] else 'Ngân sách mua + sửa'}</span><strong>{escape(budget)}</strong></div>
    </div>''', unsafe_allow_html=True)
    st.caption('Giá sau điều chỉnh = giá gốc − khấu trừ lịch sử − chi phí sửa. Ngân sách = giá gốc + chi phí sửa, chưa gồm phí sang tên. Nếu dùng trung vị, ngân sách là kịch bản mua theo trung vị.')
    if valuation['exceeds_base']:
        st.warning('Chi phí và khấu trừ vượt giá gốc. Cần thẩm định riêng, không thể đưa ra giá sau điều chỉnh từ các thông tin này.')
    if repairs['pending']:
        st.warning(f'Còn {repairs["pending"]} hạng mục chưa có giá phù hợp. Chi phí đang hiển thị chỉ là phần đã tính, không coi mục thiếu giá là miễn phí.')
    if valuation['deductions']:
        with st.expander('Chi tiết khấu trừ lịch sử', expanded=True):
            st.table([{'Yếu tố': row['label'], 'Tỷ lệ trên giá gốc': amount(row['rate'] * 100) + '%',
                       'Khoản trừ': 'Chưa có giá gốc' if row['amount'] is None else money_range(row['amount'], row['amount'])}
                      for row in valuation['deductions']])
    if repairs['rows']:
        with st.expander('Chi tiết sửa chữa & nguồn giá', expanded=True):
            for row in repairs['rows']:
                price = 'Chưa tính' if row['status'] == 'pending' else money_range(row['low'], row['high'])
                st.markdown(f'**{escape(row["label"])}: {price}**')
                st.caption(row['note'])
                if row['source']:
                    source = row['source']
                    st.markdown(f'Nguồn: [{source["name"]}]({source["url"]}) · tự ước tính theo số lượng {row["quantity"]}.')
                    if source.get('published_on'):
                        st.caption('Ngày bài giá: ' + source['published_on'])
                elif row['status'] == 'manual':
                    st.caption('Báo giá riêng do người dùng nhập.')
            st.caption(f'Bảng giá đối chiếu {catalog["checked_on"]}. {catalog["note"]}')
    else:
        st.caption('Không khai báo hư hại: chi phí sửa bằng 0; không có khấu trừ sửa chữa.')
    st.caption('Phần điều chỉnh là kịch bản theo quy tắc tham khảo, chưa được kiểm chứng là cải thiện độ chính xác của Random Forest. Giá gốc từ tin rao cũng có thể đã phản ánh tình trạng xe; cần đối chiếu trước khi trừ thêm.')
