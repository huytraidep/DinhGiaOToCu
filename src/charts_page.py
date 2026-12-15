"""Trang biểu đồ giá: phân biệt đời xe với ngày quan sát giá rao."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from .analytics import (FUEL_OPTIONS, filter_listings, fuel_listings, summarize_years,
                        summarize_history, matched_price_change)


def _select(label, options, key):
    if st.session_state.get(key) not in options:
        st.session_state.pop(key, None)
    return st.selectbox(label, options, key=key)


def _money(value):
    return f'{value:,.1f}'.replace(',', ' ').replace('.', ',') + ' triệu đồng'


def _price_chart(summary, *, history=False):
    chart_data = summary.copy()
    if history:
        # Trục thời gian UTC + tick theo đúng ngày đã ghi nhận: không chia thành giờ
        # rồi in cùng một ngày nhiều lần, không lệch ngày theo múi giờ trình duyệt.
        days = pd.to_datetime(chart_data['observed_on'], utc=True).dt.normalize()
        chart_data['observed_on'] = days.dt.strftime('%Y-%m-%dT00:00:00Z')
        chart_data['observed_day_label'] = days.dt.strftime('%d/%m/%Y')
        ticks = sorted(chart_data['observed_on'].drop_duplicates().tolist())
        axis = alt.X('observed_on:T', title='Ngày ghi nhận', scale=alt.Scale(type='utc', nice=False),
                     axis=alt.Axis(values=ticks, format='%d/%m/%Y', labelAngle=0,
                                   labelOverlap='greedy', grid=False))
        tooltips = [alt.Tooltip('observed_day_label:N', title='Ngày ghi nhận')]
    else:
        axis = alt.X('year:O', title='Năm sản xuất', sort='ascending', axis=alt.Axis(labelAngle=0))
        tooltips = [alt.Tooltip('year:O', title='Năm sản xuất')]
    tooltips += [alt.Tooltip('median:Q', title='Trung vị (triệu)', format=',.1f'),
                 alt.Tooltip('q25:Q', title='Q25 (triệu)', format=',.1f'),
                 alt.Tooltip('q75:Q', title='Q75 (triệu)', format=',.1f'),
                 alt.Tooltip('count:Q', title='Số tin', format=',.0f')]
    line = alt.Chart(chart_data).mark_line(color='#f36b28', strokeWidth=3,
        point=alt.OverlayMarkDef(size=75, filled=True, color='#f36b28')).encode(x=axis,
        y=alt.Y('median:Q', title='Giá rao (triệu đồng)', scale=alt.Scale(zero=False)), tooltip=tooltips,
    )
    return line.properties(height=330).interactive()


def _year_comparison(summary):
    st.subheader('Giá khác nhau giữa các đời xe')
    st.altair_chart(_price_chart(summary), use_container_width=True)
    st.caption('Đường cam: giá trung vị. Di chuột vào từng điểm để xem giá và số lượng tin của đời xe đó.')
    if summary['count'].lt(3).any():
        st.caption('Một số đời xe có dưới 3 tin; hãy xem số lượng tin khi đọc mức chênh lệch.')
    years = summary.year.tolist()
    if len(years) >= 2:
        first, second = st.columns(2)
        with first:
            year_a = _select('Đời xe A', years, 'compare_year_a')
        with second:
            if st.session_state.get('compare_year_b') not in years:
                st.session_state['compare_year_b'] = years[-1]
            year_b = st.selectbox('Đời xe B', years, key='compare_year_b')
        a = summary.loc[summary.year.eq(year_a)].iloc[0]
        b = summary.loc[summary.year.eq(year_b)].iloc[0]
        delta = float(b['median'] - a['median'])
        c1, c2, c3 = st.columns(3)
        c1.metric(f'Trung vị đời {year_a}', _money(a['median']))
        c2.metric(f'Trung vị đời {year_b}', _money(b['median']))
        c3.metric('Chênh lệch B so với A', _money(delta), delta=f'{delta / a["median"] * 100:+.1f}%', delta_color='off')
        st.caption(f'Đời {year_a}: {int(a["count"])} tin • Đời {year_b}: {int(b["count"])} tin. Đây là so sánh các xe khác nhau theo năm sản xuất, không phải lịch sử giá của cùng một xe.')
        changes = summary.dropna(subset=['change_million']).copy()
        st.write('**Chênh lệch so với đời xe có dữ liệu liền trước**')
        bars = alt.Chart(changes).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            x=alt.X('year:O', title='Năm sản xuất'),
            y=alt.Y('change_million:Q', title='Chênh lệch (triệu đồng)'),
            color=alt.condition(alt.datum.change_million >= 0, alt.value('#f36b28'), alt.value('#276782')),
            tooltip=[alt.Tooltip('year:O', title='Đời xe'), alt.Tooltip('previous_year:O', title='So với đời'),
                     alt.Tooltip('change_million:Q', title='Chênh (triệu)', format='+,.1f'),
                     alt.Tooltip('change_pct:Q', title='Chênh (%)', format='+.1f')],
        ).properties(height=200)
        st.altair_chart(bars, use_container_width=True)
    else:
        st.info('Bộ lọc hiện chỉ có một năm sản xuất. Mở rộng bộ lọc để so sánh các đời xe.')
    st.caption('Phiên bản, hộp số, số km và tình trạng xe có thể làm giá chênh lệch. Biểu đồ không chứng minh mức mất giá hằng năm của một chiếc xe.')
    table = summary.rename(columns={'year': 'Năm sản xuất', 'median': 'Trung vị (triệu)',
        'q25': 'Q25 (triệu)', 'q75': 'Q75 (triệu)', 'count': 'Số tin', 'previous_year': 'So với đời',
        'change_million': 'Chênh (triệu)', 'change_pct': 'Chênh (%)'})
    with st.expander('Xem bảng số liệu theo năm sản xuất'):
        st.dataframe(table.round(2), use_container_width=True, hide_index=True)
        st.download_button('Tải bảng CSV', data=table.to_csv(index=False).encode('utf-8-sig'),
                           file_name='gia_theo_nam_san_xuat.csv', mime='text/csv')


def _history_chart(history, *, is_demo):
    st.subheader('Giá rao thay đổi theo ngày ghi nhận')
    if is_demo:
        st.info('Chưa có lịch sử giá rao thật. Phần này sẽ có dữ liệu sau lần cập nhật thật đầu tiên.')
        return
    if history.empty:
        st.info('Chưa có lịch sử phù hợp với bộ lọc này. Hãy mở rộng bộ lọc hoặc chờ các lần cập nhật tiếp theo.')
        return
    dates = pd.to_datetime(history['observed_on'], errors='coerce').dropna()
    if dates.empty:
        st.info('Chưa có ngày ghi nhận hợp lệ cho bộ lọc này.')
        return
    minimum, maximum = dates.min().date(), dates.max().date()
    chosen = st.date_input('Khoảng ngày ghi nhận', value=(minimum, maximum), min_value=minimum,
                           max_value=maximum, key=f'history_dates_{minimum}_{maximum}')
    if not isinstance(chosen, (tuple, list)) or len(chosen) != 2:
        st.info('Chọn đủ ngày bắt đầu và ngày kết thúc để xem biểu đồ.')
        return
    selected = history.loc[pd.to_datetime(history.observed_on).between(pd.Timestamp(chosen[0]), pd.Timestamp(chosen[1]))].copy()
    summary = summarize_history(selected)
    if summary.empty:
        st.info('Khoảng ngày đã chọn chưa có quan sát giá.')
        return
    if len(summary) == 1:
        day = summary.iloc[0]
        st.info(f'Mới có 1 ngày ghi nhận ({day["observed_on"]:%d/%m/%Y}). Chưa đủ dữ liệu để kết luận giá tăng hay giảm; các điểm tiếp theo sẽ xuất hiện sau những lần cập nhật 07:00 hằng ngày.')
    st.altair_chart(_price_chart(summary, history=True), use_container_width=True)
    st.caption('Mỗi điểm là trung vị của các tin thực sự được quan sát trong ngày đó. Không điền giá cho ngày thiếu dữ liệu. Mẫu tin khác nhau giữa các ngày có thể làm trung vị thay đổi.')
    change = matched_price_change(selected)
    if change:
        st.metric('Thay đổi trung vị trên cùng các tin được thấy lại', _money(change['change_million']),
                  delta=f'{change["change_pct"]:+.1f}%', delta_color='off')
        st.caption(f'So sánh {change["count"]} URL xuất hiện cả ngày {change["previous_date"]:%d/%m/%Y} và {change["latest_date"]:%d/%m/%Y}; tỷ lệ là trung vị mức thay đổi của từng tin.')
    elif len(summary) >= 2:
        st.caption('Hai ngày gần nhất chưa có tin trùng URL để so sánh mức đổi giá trên cùng một xe.')
    table = summary.rename(columns={'observed_on': 'Ngày ghi nhận', 'median': 'Trung vị (triệu)',
                                    'q25': 'Q25 (triệu)', 'q75': 'Q75 (triệu)', 'count': 'Số tin'})
    with st.expander('Xem bảng lịch sử giá'):
        st.dataframe(table.round(2), use_container_width=True, hide_index=True)
        st.download_button('Tải lịch sử CSV', data=table.to_csv(index=False).encode('utf-8-sig'),
                           file_name='lich_su_gia_rao.csv', mime='text/csv')


def render_price_charts(data: pd.DataFrame, history: pd.DataFrame, *, is_demo: bool):
    st.header('Biểu đồ giá xe')
    st.caption('Khám phá chênh lệch giá giữa các đời xe và theo dõi giá rao được ghi nhận qua thời gian.')
    if is_demo:
        st.info('Biểu đồ theo năm sản xuất đang dùng dữ liệu giả lập để minh họa.')
    c1, c2, c3 = st.columns(3)
    with c3:
        fuel = st.selectbox('Nhiên liệu', FUEL_OPTIONS, key='chart_fuel')
    fuel_data = fuel_listings(data, fuel)
    if fuel_data.empty:
        st.info(f'Chưa có dữ liệu xe {fuel.lower()} để vẽ biểu đồ.')
        return
    with c1:
        brand = _select('Hãng xe', sorted(fuel_data.brand.unique()), 'chart_brand')
    with c2:
        models = sorted(fuel_data.loc[fuel_data.brand.eq(brand), 'model'].unique())
        model = _select('Dòng xe', models, 'chart_model')
    scoped = filter_listings(data, brand=brand, model=model, fuel=fuel)
    minimum, maximum = int(scoped.year.min()), int(scoped.year.max())
    if minimum < maximum:
        years = st.slider('Khoảng năm sản xuất', min_value=minimum, max_value=maximum, value=(minimum, maximum),
                          key=f'chart_years_{brand}_{model}_{fuel}')
    else:
        years = (minimum, maximum)
        st.caption(f'Năm sản xuất đang có: {minimum}')
    with st.expander('Bộ lọc chi tiết'):
        vcol, tcol, lcol = st.columns(3)
        with vcol:
            version = _select('Phiên bản', ['Tất cả'] + sorted(scoped.version.unique()), 'chart_version')
        with tcol:
            transmission = _select('Hộp số', ['Tất cả'] + sorted(scoped.transmission.unique()), 'chart_transmission')
        with lcol:
            location = _select('Khu vực', ['Tất cả'] + sorted(scoped.location.unique()), 'chart_location')
    filters = dict(brand=brand, model=model, fuel=fuel, years=years,
                   version=None if version == 'Tất cả' else version,
                   transmission=None if transmission == 'Tất cả' else transmission,
                   location=None if location == 'Tất cả' else location)
    selected = filter_listings(data, **filters)
    selected_history = filter_listings(history, **filters)
    st.write(f'**{brand} {model} • {fuel} • Đời {years[0]}–{years[1]}**')
    c_count, c_price, c_years = st.columns(3)
    c_count.metric('Tin xe trong bộ lọc', len(selected))
    c_price.metric('Giá rao trung vị', _money(selected.price_million.median()) if not selected.empty else 'Chưa có dữ liệu')
    c_years.metric('Số năm sản xuất có dữ liệu', selected.year.nunique())
    year_tab, history_tab = st.tabs(['So sánh năm sản xuất', 'Lịch sử giá theo ngày'])
    with year_tab:
        summary = summarize_years(selected)
        if summary.empty:
            st.info('Không có tin phù hợp. Hãy mở rộng khoảng năm hoặc các bộ lọc chi tiết.')
        else:
            _year_comparison(summary)
    with history_tab:
        _history_chart(selected_history, is_demo=is_demo)
    st.caption('Nguồn: dữ liệu mẫu giả lập.' if is_demo else 'Nguồn: giá rao công khai trên Bonbanh; giá giao dịch có thể khác.')
