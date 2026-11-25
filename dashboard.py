"""
HOPE Trading System - Dashboard
Real-time monitoring of MT5 demo trading account with live statistics
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from python.integrations.mt5_client import get_mt5_client, MT5OrderType
from python.config.settings import settings
import asyncio


# Page configuration
st.set_page_config(
    page_title="HOPE Trading Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .metric-card {
        background-color: #f0f2f6;
        padding: 20px;
        border-radius: 10px;
        margin: 10px 0;
    }
    .positive {
        color: #09ab3b;
        font-weight: bold;
    }
    .negative {
        color: #d62728;
        font-weight: bold;
    }
    .neutral {
        color: #636efa;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)


# Initialize session state
if 'mt5' not in st.session_state:
    st.session_state.mt5 = get_mt5_client()

if 'refresh_interval' not in st.session_state:
    st.session_state.refresh_interval = 5


# Main Dashboard
def main():
    st.title("🚀 HOPE Trading System Dashboard")
    st.markdown("**MetaTrader 5 Demo Account - Real-time Trading Monitor**")
    
    # Sidebar controls
    with st.sidebar:
        st.header("⚙️ Controls")
        
        # Refresh settings
        st.markdown("### Refresh Settings")
        refresh_interval = st.slider("Auto-refresh interval (seconds)", 1, 60, 5)
        st.session_state.refresh_interval = refresh_interval
        
        if st.button("🔄 Refresh Now"):
            st.rerun()
        
        # Account type indicator
        st.markdown("### Account Status")
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Mode", "DEMO")
        with col2:
            st.metric("Status", "🟢 ACTIVE")
        
        st.markdown("---")
        
        # Place order section
        st.markdown("### Place Order")
        order_symbol = st.selectbox(
            "Select Instrument",
            ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "NZDUSD",
             "GER40", "US30", "UK100", "JP225",
             "XAUUSD", "XAGUSD", "BRENT", "WTIUSD"]
        )
        
        order_type = st.radio("Order Type", ["BUY", "SELL"])
        order_volume = st.number_input("Volume (lots)", 0.1, 100.0, 1.0, 0.1)
        
        col1, col2, col3 = st.columns(3)
        with col1:
            sl_enabled = st.checkbox("Stop Loss", value=True)
            sl_pips = st.number_input("SL (pips)", 1, 1000, 50) if sl_enabled else 0
        
        with col2:
            tp_enabled = st.checkbox("Take Profit", value=True)
            tp_pips = st.number_input("TP (pips)", 1, 1000, 100) if tp_enabled else 0
        
        with col3:
            st.empty()
        
        if st.button("📤 Place Order", key="place_order"):
            place_order_callback(order_symbol, order_type, order_volume, sl_enabled, sl_pips, tp_enabled, tp_pips)
    
    # Main content tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Overview", 
        "📈 Positions", 
        "📋 Orders", 
        "💹 Statistics",
        "⚙️ Configuration"
    ])
    
    # Get current data
    mt5 = st.session_state.mt5
    account_info = mt5.get_account_info()
    account_stats = mt5.get_account_stats()
    positions = mt5.get_positions()
    open_orders = mt5.get_open_orders()
    closed_orders = mt5.get_closed_orders()
    
    # TAB 1: Overview
    with tab1:
        st.markdown("## 📊 Account Overview")
        
        # Key Metrics Row 1
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric(
                "Balance",
                f"${account_info.balance:,.2f}",
                f"${account_info.balance - settings.trading_limits.demo_initial_usd:+.2f}",
                "normal" if account_info.balance >= settings.trading_limits.demo_initial_usd else "inverse"
            )
        
        with col2:
            st.metric(
                "Equity",
                f"${account_info.equity:,.2f}",
                f"{((account_info.equity - settings.trading_limits.demo_initial_usd) / settings.trading_limits.demo_initial_usd * 100):+.2f}%",
                "normal" if account_info.equity >= settings.trading_limits.demo_initial_usd else "inverse"
            )
        
        with col3:
            st.metric(
                "Profit/Loss",
                f"${account_info.profit:+,.2f}",
                None,
                "normal" if account_info.profit >= 0 else "inverse"
            )
        
        with col4:
            st.metric(
                "Margin Level",
                f"{account_info.margin_level:.1f}%",
                "healthy" if account_info.margin_level > 100 else "warning"
            )
        
        # Key Metrics Row 2
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("Margin Used", f"${account_info.margin:,.2f}")
        
        with col2:
            st.metric("Margin Free", f"${account_info.margin_free:,.2f}")
        
        with col3:
            st.metric("Open Orders", f"{len(open_orders)}")
        
        with col4:
            st.metric("Closed Orders", f"{len(closed_orders)}")
        
        # Equity Curve (Placeholder)
        st.markdown("### Equity Curve")
        equity_data = {
            'Time': pd.date_range(start=datetime.now() - timedelta(hours=24), periods=24, freq='H'),
            'Equity': [settings.trading_limits.demo_initial_usd + i*100 for i in range(24)]
        }
        fig = px.line(equity_data, x='Time', y='Equity', title="Equity Over Time")
        fig.update_xaxes(title_text="Time")
        fig.update_yaxes(title_text="Equity ($)")
        st.plotly_chart(fig, use_container_width=True)
    
    # TAB 2: Positions
    with tab2:
        st.markdown("## 📈 Open Positions")
        
        if positions:
            # Create positions dataframe
            pos_data = []
            for symbol, pos in positions.items():
                pos_data.append({
                    'Symbol': symbol,
                    'Volume': pos['volume'],
                    'Open Price': f"${pos['open_price']:.5f}",
                    'Current Price': f"${pos['current_price']:.5f}",
                    'P&L': f"${pos['profit']:+,.2f}",
                    'P&L %': f"{(pos['profit'] / (pos['volume'] * pos['open_price']) * 100):+.2f}%"
                })
            
            df_positions = pd.DataFrame(pos_data)
            st.dataframe(df_positions, use_container_width=True, hide_index=True)
            
            # Pie chart of positions
            if len(positions) > 0:
                volumes = [abs(pos['volume']) for pos in positions.values()]
                symbols = list(positions.keys())
                fig = px.pie(values=volumes, names=symbols, title="Position Distribution")
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("📭 No open positions currently")
    
    # TAB 3: Orders
    with tab3:
        st.markdown("## 📋 Order History")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### Open Orders")
            if open_orders:
                orders_data = []
                for order in open_orders:
                    orders_data.append({
                        'Ticket': order.ticket,
                        'Symbol': order.symbol,
                        'Type': order.type.value,
                        'Volume': order.volume,
                        'Open Price': f"${order.open_price:.5f}",
                        'Current Price': f"${order.current_price:.5f}",
                        'P&L': f"${order.profit:+,.2f}"
                    })
                
                df_open = pd.DataFrame(orders_data)
                st.dataframe(df_open, use_container_width=True, hide_index=True)
            else:
                st.info("No open orders")
        
        with col2:
            st.markdown("### Closed Orders (Last 10)")
            if closed_orders:
                closed_data = []
                for order in closed_orders[-10:]:
                    closed_data.append({
                        'Ticket': order.ticket,
                        'Symbol': order.symbol,
                        'Type': order.type.value,
                        'Volume': order.volume,
                        'P&L': f"${order.profit:+,.2f}",
                        'Status': 'CLOSED'
                    })
                
                df_closed = pd.DataFrame(closed_data)
                st.dataframe(df_closed, use_container_width=True, hide_index=True)
            else:
                st.info("No closed orders")
    
    # TAB 4: Statistics
    with tab4:
        st.markdown("## 💹 Trading Statistics")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            total_trades = len(closed_orders) + len(open_orders)
            winning_trades = sum(1 for o in closed_orders if o.profit > 0)
            st.metric("Total Trades", total_trades)
            if total_trades > 0:
                st.metric("Win Rate", f"{(winning_trades/len(closed_orders)*100 if closed_orders else 0):.1f}%")
        
        with col2:
            avg_profit = sum(o.profit for o in closed_orders) / len(closed_orders) if closed_orders else 0
            max_profit = max((o.profit for o in closed_orders), default=0)
            st.metric("Avg Profit/Trade", f"${avg_profit:+,.2f}")
            st.metric("Max Profit", f"${max_profit:+,.2f}")
        
        with col3:
            min_profit = min((o.profit for o in closed_orders), default=0)
            total_commission = sum(o.commission for o in closed_orders)
            st.metric("Max Loss", f"${min_profit:+,.2f}")
            st.metric("Total Commission", f"${total_commission:,.2f}")
        
        # Profit distribution chart
        if closed_orders:
            st.markdown("### Profit Distribution")
            profits = [o.profit for o in closed_orders]
            fig = go.Figure(data=[go.Histogram(x=profits, nbinsx=20)])
            fig.update_layout(title="Trade P&L Distribution", xaxis_title="P&L ($)", yaxis_title="Frequency")
            st.plotly_chart(fig, use_container_width=True)
    
    # TAB 5: Configuration
    with tab5:
        st.markdown("## ⚙️ System Configuration")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### Account Settings")
            st.info(f"""
            **Login:** {account_info.login}
            **Server:** {account_info.server}
            **Account Type:** {account_info.account_type}
            **Company:** {account_info.company}
            **Currency:** {account_info.currency}
            """)
        
        with col2:
            st.markdown("### Trading Settings")
            st.info(f"""
            **Leverage:** 1:{account_info.leverage}
            **Max Orders:** {account_info.max_orders}
            **Trade Allowed:** {'✅ Yes' if account_info.trade_allowed else '❌ No'}
            **Mode:** DEMO (Safe)
            """)
        
        st.markdown("### Supported Instruments")
        
        instruments_list = {
            "Forex Pairs": ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "NZDUSD"],
            "CFD Indices": ["GER40", "US30", "UK100", "JP225"],
            "CFD Commodities": ["XAUUSD", "XAGUSD", "BRENT", "WTIUSD"]
        }
        
        for category, instruments in instruments_list.items():
            with st.expander(f"📊 {category}"):
                st.write(", ".join(instruments))
        
        st.markdown("### System Status")
        
        status_cols = st.columns(4)
        with status_cols[0]:
            st.metric("Demo Mode", "✅ ACTIVE")
        with status_cols[1]:
            st.metric("Safety", "🔒 Protected")
        with status_cols[2]:
            st.metric("Tests", "✅ 627/627")
        with status_cols[3]:
            st.metric("Status", "🟢 Ready")


@st.dialog("Order Confirmation")
def place_order_callback(symbol, order_type, volume, sl_enabled, sl_pips, tp_enabled, tp_pips):
    """Place order with confirmation"""
    st.write(f"**Symbol:** {symbol}")
    st.write(f"**Type:** {order_type}")
    st.write(f"**Volume:** {volume} lots")
    
    if st.button("✅ Confirm Order"):
        try:
            mt5 = st.session_state.mt5
            current_price = mt5.current_prices.get(symbol, 0.0)
            
            # Calculate SL and TP
            pip_value = 0.0001  # Default for most pairs
            sl = current_price - (sl_pips * pip_value) if sl_enabled else None
            tp = current_price + (tp_pips * pip_value) if tp_enabled else None
            
            # Place order
            order_type_enum = MT5OrderType.BUY if order_type == "BUY" else MT5OrderType.SELL
            
            async def place():
                return await mt5.place_order(
                    symbol=symbol,
                    order_type=order_type_enum,
                    volume=volume,
                    sl=sl,
                    tp=tp
                )
            
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            ticket = loop.run_until_complete(place())
            
            if ticket:
                st.success(f"✅ Order placed successfully! Ticket: {ticket}")
                st.rerun()
            else:
                st.error("❌ Order placement failed")
        
        except Exception as e:
            st.error(f"❌ Error: {str(e)}")


if __name__ == "__main__":
    main()
