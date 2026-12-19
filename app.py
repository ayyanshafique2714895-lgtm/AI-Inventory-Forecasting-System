import streamlit as st
import pandas as pd

from src.pdf_report import generate_pdf_report
import csv
from planning import read_sales, predict, plan
from src.analytics import calculate_kpis
from src.visualizations import (
    get_sales_by_product,
    get_revenue_by_product,
    get_stock_by_product,
    get_daily_sales
)

st.set_page_config(
    page_title="AI Inventory Forecasting System",
    page_icon="📦",
    layout="wide"
)

uploaded_file = st.sidebar.file_uploader(
    "Upload Sales CSV",
    type=["csv"]
)

st.sidebar.caption("CSV fields: Date (YYYY-MM-DD), Product, Category, Units_Sold, Price, Stock_Level. Use one row per product per day, including zero sales.")
try:
    df = read_sales(uploaded_file)
except (csv.Error, ValueError, OverflowError) as exc:
    st.error(f"Could not load sales. {exc}")
    st.stop()
if uploaded_file is None:
    st.sidebar.info("Sample data · No live inventory connected")
if df.duplicated(["Product","Date"]).any():
    st.warning("Multiple records on the same product date. Sales are summed and the last stock entry is used. Check for duplicate rows.")
span = df.groupby("Product").Date.agg(["min","max","nunique"])
if ((span["max"]-span["min"]).dt.days+1 > span["nunique"]).any():
    st.warning("Missing dates are excluded from sales averages. Include zero-sales days to avoid overstating demand.")
st.sidebar.subheader("Filters")

category_options = ["All Categories"] + list(df["Category"].unique())

selected_category = st.sidebar.selectbox(
    "Select Category",
    category_options
)

if selected_category != "All Categories":
    df = df[df["Category"] == selected_category]

product_options = ["All Products"] + list(df["Product"].unique())

selected_product = st.sidebar.selectbox(
    "Select Product",
    product_options
)

if selected_product != "All Products":
    df = df[df["Product"] == selected_product]
total_units, total_revenue, lowest_stock, best_product = calculate_kpis(df)
latest = df.drop_duplicates("Product", keep="last")
lowest_stock = latest.Stock_Level.min()

st.sidebar.title("📦 Inventory AI")

page = st.sidebar.radio(
    "Navigation",
    [
        "🏠 Dashboard",
        "📊 Analytics",
        "🤖 AI Forecast",
        "📦 Inventory Health",
        "📄 Reports"
    ]
)

if page == "🏠 Dashboard":
    st.title("📦 AI Inventory Forecasting Dashboard")
    st.markdown("AI-powered sales forecasting and inventory decision support for small businesses.")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
     st.metric("📦 Total Units Sold", f"{total_units:,}")

    with col2:
     st.metric("💰 Revenue", f"${total_revenue:,.0f}")

    with col3:
     st.metric("⚠️ Lowest Stock", lowest_stock)

    with col4:
     st.metric("🏆 Best Seller", best_product)

    st.divider()

    st.subheader("📊 Sales Data")
    st.dataframe(
    df,
    width="stretch",
    height=400
)
    st.divider()

    st.subheader("📈 Sales Trend")

    daily_sales = (
        df.groupby("Date")["Revenue"]
        .sum()
        .reset_index()
    )

    st.line_chart(
        daily_sales.set_index("Date")
    )

elif page == "📊 Analytics":
    st.title("📊 Analytics")

    st.subheader("📈 Sales by Product")
    sales_by_product = get_sales_by_product(df)
    st.bar_chart(sales_by_product)

    st.divider()

    st.subheader("💰 Revenue by Product")
    df["Revenue"] = df["Units_Sold"] * df["Price"]
    revenue_by_product = get_revenue_by_product(df)
    st.bar_chart(revenue_by_product)

    st.divider()

    st.subheader("📦 Stock Level by Product")
    stock_by_product = get_stock_by_product(latest)
    st.bar_chart(stock_by_product)

    st.divider()

    st.subheader("📉 Sales Trend")
    daily_sales = get_daily_sales(df)
    st.line_chart(daily_sales)

elif page == "🤖 AI Forecast":

    st.title("🤖 AI Sales Forecast")

    # Select product
    forecast_product = st.selectbox(
        "Select Product",
        df["Product"].unique()
    )

    # Select forecast period
    forecast_days = st.selectbox(
        "Forecast Period",
        [7, 30, 90],
        index=0
    )

    # Generate forecast
    product_history = df[df["Product"] == forecast_product]

    if product_history.Date.nunique() < 5:
        st.warning(
            "Not enough historical data to generate a reliable forecast. "
            "Please upload at least 5 distinct sales dates for this product."
        )
        st.stop()
    forecast_df, method, score, count = predict(product_history, forecast_days)
    st.caption(f"{method} · Forecast starts after the last recorded date.")
    if score is None:
        st.info("No error estimate available. Use at least 28 consecutive daily records.")
    else:
        st.metric("Mean absolute error", f"{score:.2f} units/day")
        st.caption(f"Average absolute prediction error on the last {count} recorded days withheld from training. Lower is better.")
    total_forecast = forecast_df["Predicted Units Sold"].sum()
    avg_forecast = forecast_df["Predicted Units Sold"].mean()

    col1, col2 = st.columns(2)

    with col1:
        st.metric(
            "Expected Units Sold",
            f"{total_forecast:.0f}"
        )

    with col2:
        st.metric(
            "Average Daily Demand",
            f"{avg_forecast:.1f}"
        )
    st.subheader("Forecast Table")

    st.dataframe(
        forecast_df,
        width="stretch"
    )

    st.subheader("Forecast Trend")

    st.line_chart(
        forecast_df,
        x="Day",
        y="Predicted Units Sold"
    )

elif page == "📦 Inventory Health":
    st.title("📦 Inventory Health")

    st.caption("Enter supplier lead time, extra days for delays and the interval between orders. These are planning assumptions.")
    a,b,c = st.columns(3)
    lead = a.number_input("Lead time (days)", 1, 365, 7)
    safety = b.number_input("Safety stock (days)", 0, 365, 3)
    cycle = c.number_input("Order interval (days)", 1, 365, 14)
    table = pd.DataFrame([{"Product": name, **plan(g,lead,safety,cycle)}
                          for name,g in df.groupby("Product")]).sort_values("Days left")
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Uses the latest stock and up to 28 recorded sales days per product. At or below the reorder point, order enough for lead time, safety stock and one order interval. Urgent means stock may run out before delivery. Blank days left means no recent sales. Check dates and subtract incoming orders before purchasing.")

elif page == "📄 Reports":
    st.title("📄 Reports")
    pdf_buffer = generate_pdf_report(
    total_units,
    total_revenue,
    lowest_stock,
    best_product
)

    st.download_button(
    label="📄 Download PDF Report",
    data=pdf_buffer,
    file_name="ai_inventory_report.pdf",
    mime="application/pdf"
)

    st.divider()

    df["Revenue"] = df["Units_Sold"] * df["Price"]

    inventory_csv = df.to_csv(index=False)

    st.subheader("📄 Download Full Inventory Report")
    st.download_button(
        label="⬇️ Download Full Inventory Report",
        data=inventory_csv,
        file_name="full_inventory_report.csv",
        mime="text/csv"
    )

    st.divider()

    forecast_product = st.selectbox(
        "Select product for forecast report",
        df["Product"].unique()
    )
    product_history = df[df["Product"] == forecast_product]

    if product_history.Date.nunique() < 5:
        st.warning(
            "Not enough historical data to generate a reliable forecast. "
            "Please upload at least 5 distinct sales dates for this product."
        )
        st.stop()
    forecast_df = predict(product_history, 7)[0]
    forecast_csv = forecast_df.to_csv(index=False)

    st.subheader("📄 Download AI Forecast Report")
    st.download_button(
        label="⬇️ Download Forecast Report",
        data=forecast_csv,
        file_name="ai_forecast_report.csv",
        mime="text/csv"
    )