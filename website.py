"""Public Streamlit storefront for the takeaway ordering simulator."""
import os
import secrets
import streamlit as st
from menu import format_price
from tracking_ui import show_tracking, show_staff
from account_ui import show_account, show_registration, show_email_verification, show_invitation_registration, account_headers
from ingredients_ui import show_ingredients_page
from web_client import APIError, request_api


def _load_streamlit_secrets_into_environment():
    """Make Streamlit Cloud secrets available to the existing API boundary.

    Streamlit Cloud exposes deployment secrets through ``st.secrets`` rather
    than process environment variables.  BiteBox deliberately keeps its
    website/API boundary in environment variables so the same code works with
    local development and other Python hosts.  Copy only the known settings so
    a Streamlit deployment can use the embedded demo mode without changing the
    local or two-service code paths.
    """
    for key in (
        "TAKEAWAY_API_URL",
        "TAKEAWAY_WEBSITE_URL",
        "TAKEAWAY_DATABASE_PATH",
        "TAKEAWAY_TEMPORARY_DEMO",
        "TAKEAWAY_STAFF_USERNAME",
        "TAKEAWAY_STAFF_PASSWORD",
        "TAKEAWAY_ADMIN_USERNAME",
        "TAKEAWAY_ADMIN_PASSWORD",
        "TAKEAWAY_ADMIN_PASSCODE",
        "SMTP_HOST",
        "SMTP_PORT",
        "SMTP_USER",
        "SMTP_PASS",
        "TAKEAWAY_DEV_LOG_EMAILS",
    ):
        try:
            value = st.secrets.get(key)
        except Exception:
            value = None
        if value is not None and str(value).strip():
            os.environ[key] = str(value)


_load_streamlit_secrets_into_environment()

st.set_page_config(page_title="BiteBox | Fresh food, fast", page_icon="🍔", layout="wide")
# Remove query parameters from the visible URL before rendering external assets.
if st.query_params.get('nav') == 'home':
    st.session_state['staff_page'] = False
    st.session_state['account_page'] = False
    st.session_state['ingredients_page'] = False
    st.session_state.pop('admin_invite_token', None)
    del st.query_params['nav']
elif st.query_params.get('nav') == 'admin':
    st.session_state['account_page'] = True
    st.session_state['sign_in_role_selector'] = 'Administrator Sign In'
    st.session_state['sign_in_role'] = 'admin'
    st.session_state['staff_page'] = False
    del st.query_params['nav']
elif st.query_params.get('nav') == 'customer':
    st.session_state['account_page'] = True
    st.session_state['sign_in_role_selector'] = 'Customer Sign In'
    st.session_state['sign_in_role'] = 'customer'
    st.session_state['staff_page'] = False
    del st.query_params['nav']
if 'admin_invite' in st.query_params:
    st.session_state['admin_invite_token'] = st.query_params['admin_invite'][:128]
    del st.query_params['admin_invite']
    st.session_state['staff_page'] = False
if 'reset_token' in st.query_params:
    st.session_state['reset_password_token'] = st.query_params['reset_token'][:128]
    del st.query_params['reset_token']
    st.session_state['account_page'] = 'forgot_password'
    st.session_state['staff_page'] = False
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;600;700&family=Outfit:wght@600;700;800&display=swap');
:root{--ink:#17211b;--muted:#68736c;--cream:#f8f4ec;--orange:#ff5a1f;--green:#1f6b45}
.stApp{background:var(--cream);color:var(--ink);font-family:'DM Sans',sans-serif}.block-container{max-width:1180px;padding-top:1.2rem;padding-bottom:4rem}
h1,h2,h3{font-family:'Outfit',sans-serif!important;letter-spacing:-.025em}[data-testid="stHeader"]{background:transparent}
.site-nav{display:flex;align-items:center;justify-content:space-between;padding:.4rem 0 1.2rem}.brand,a.brand,a.brand:hover,a.brand:visited,a.brand:active{display:flex;align-items:center;gap:.65rem;font:800 1.35rem 'Outfit';color:var(--ink)!important;text-decoration:none!important;cursor:pointer}.brand-mark{display:grid;place-items:center;width:38px;height:38px;border-radius:12px;background:var(--orange);color:#fff}.nav-note{color:var(--muted);font-size:.9rem}
.hero{position:relative;overflow:hidden;padding:3.6rem 4rem;border-radius:30px;color:#fff;background:linear-gradient(120deg,#163f2b,#1f6b45 62%,#2e875c);box-shadow:0 18px 50px rgba(31,107,69,.18)}.hero:after{content:'🍔';position:absolute;right:4%;top:-20%;font-size:14rem;opacity:.16;transform:rotate(-10deg)}.eyebrow{display:inline-block;padding:.42rem .72rem;border-radius:999px;background:#ffffff24;font-weight:700;font-size:.78rem;letter-spacing:.08em;text-transform:uppercase}.hero h1{max-width:650px;margin:.9rem 0 .65rem;color:#fff;font-size:clamp(2.6rem,6vw,5rem);line-height:.94}.hero p{max-width:560px;margin:0;color:#e8f4ed;font-size:1.05rem;line-height:1.65}.hero-points{display:flex;gap:1.4rem;margin-top:1.6rem;font-weight:600;font-size:.88rem}
.kicker{color:var(--orange);font-weight:800;font-size:.78rem;letter-spacing:.09em;text-transform:uppercase;margin-top:2.6rem}.section-title{margin:.2rem 0 .25rem;font:800 2.1rem 'Outfit'}.section-copy{color:var(--muted);margin-bottom:1.25rem}
.food-card{min-height:178px;padding:1.35rem;margin-bottom:1rem;border:1px solid #e8e0d4;border-radius:22px;background:#fff;box-shadow:0 8px 25px #2027230e;transition:.18s}.food-card:hover{transform:translateY(-3px);box-shadow:0 13px 30px #2027231a}.food-icon{display:grid;place-items:center;width:52px;height:52px;border-radius:16px;background:#fff0e8;font-size:1.65rem}.food-name{margin-top:.9rem;font:700 1.05rem 'Outfit'}.food-meta{display:flex;justify-content:space-between;align-items:center;margin-top:.45rem}.food-price{color:var(--green);font-weight:800}.stock{color:var(--muted);font-size:.78rem}.sold{color:#b42318}
.basket{padding:1.35rem;border-radius:24px;background:#fff;border:1px solid #e8e0d4;box-shadow:0 12px 35px #20272312}.basket-title{font:800 1.4rem 'Outfit';margin-bottom:.2rem}.basket-line{display:flex;justify-content:space-between;gap:1rem;padding:.7rem 0;border-bottom:1px solid #eee8df}.basket-line small{color:var(--muted)}.basket-total{display:flex;justify-content:space-between;margin-top:1rem;font:800 1.2rem 'Outfit'}.empty{text-align:center;padding:2.4rem 1rem;color:var(--muted)}.empty span{display:block;font-size:2.5rem;margin-bottom:.5rem}
.footer{margin-top:3.5rem;padding:1.6rem 0;border-top:1px solid #ddd5c9;color:var(--muted);font-size:.84rem;text-align:center}
.stButton>button,.stFormSubmitButton>button{border-radius:12px;font-weight:700;min-height:2.8rem;background:#fff;color:var(--ink);border:1px solid #d9d1c6}.stButton>button:hover,.stFormSubmitButton>button:hover{color:var(--orange);border-color:var(--orange)}.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"]{background:var(--orange);border-color:var(--orange);color:#fff}[data-testid="stForm"]{border:0;padding:0}[data-testid="stMetric"]{padding:1rem;background:#fff;border:1px solid #e8e0d4;border-radius:16px}[data-testid="stDataFrame"]{border-radius:15px;overflow:hidden}button[data-baseweb="tab"]{font-weight:700}
@keyframes bitebox-spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
@keyframes bitebox-pulse { 0% { box-shadow: 0 0 0 0 rgba(255,90,31,0.6); } 70% { box-shadow: 0 0 0 12px rgba(255,90,31,0); } 100% { box-shadow: 0 0 0 0 rgba(255,90,31,0); } }
@keyframes bitebox-shimmer { 0% { background-position: -200% 0; } 100% { background-position: 200% 0; } }

/* Top-right header spinner with Loading label */
[data-testid="stStatusWidget"] {
    background: #ff5a1f !important;
    color: #ffffff !important;
    border-radius: 20px !important;
    padding: 6px 16px !important;
    font-weight: 700 !important;
    box-shadow: 0 4px 15px rgba(255,90,31,0.4) !important;
    animation: bitebox-pulse 1.8s infinite !important;
}
[data-testid="stStatusWidget"] svg {
    color: #ffffff !important;
    fill: #ffffff !important;
}
[data-testid="stStatusWidget"] button {
    color: transparent !important;
    fill: #ffffff !important;
    pointer-events: none !important;
    cursor: default !important;
    font-size: 0 !important;
    line-height: 0 !important;
}
[data-testid="stStatusWidget"] button::after {
    content: "Loading..." !important;
    font-size: 0.875rem !important;
    line-height: normal !important;
    font-weight: 700 !important;
    color: #ffffff !important;
    visibility: visible !important;
}

/* Enhanced Noticeable Spinner */
[data-testid="stSpinner"] {
    padding: 1.2rem 1.5rem !important;
    border-radius: 18px !important;
    background: #ffffff !important;
    border: 2px solid var(--orange) !important;
    box-shadow: 0 10px 30px rgba(255,90,31,0.2) !important;
    display: inline-flex !important;
    align-items: center !important;
    gap: 1rem !important;
    margin: 1rem 0 !important;
}
[data-testid="stSpinner"] > div {
    display: inline-flex !important;
    align-items: center !important;
    gap: 1rem !important;
}
[data-testid="stSpinner"] svg { display: none !important; }
[data-testid="stSpinner"] [data-testid="stSpinnerIcon"], [data-testid="stSpinner"] i {
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    width: 38px !important;
    height: 38px !important;
    border-radius: 12px !important;
    background: var(--orange) !important;
    color: #fff !important;
    font-family: 'Outfit', sans-serif !important;
    font-weight: 800 !important;
    font-size: 1.25rem !important;
    animation: bitebox-spin 0.9s linear infinite !important;
    box-shadow: 0 4px 12px rgba(255,90,31,0.4) !important;
}
[data-testid="stSpinner"] [data-testid="stSpinnerIcon"]::before { content: "🍔"; }
[data-testid="stSpinner"] p, [data-testid="stSpinner"] span:not([data-testid="stSpinnerIcon"]) {
    font-family: 'Outfit', sans-serif !important;
    font-weight: 700 !important;
    color: var(--ink) !important;
    font-size: 1.1rem !important;
}

/* Styled Progress Bar */
[data-testid="stProgress"] > div > div {
    background-color: #f1e8dc !important;
    border-radius: 12px !important;
    height: 14px !important;
    overflow: hidden !important;
}
[data-testid="stProgress"] [role="progressbar"] {
    background: linear-gradient(90deg, #ff5a1f, #ff8c42, #ff5a1f) !important;
    background-size: 200% 100% !important;
    animation: bitebox-shimmer 2s linear infinite !important;
    border-radius: 12px !important;
}

/* Clickable Brand Logo Button Across All Views */
div[class*="st-key-nav_logo"] button {
    text-decoration: none !important;
    background: transparent !important;
    border: none !important;
    padding: 0 !important;
    display: inline-flex !important;
    align-items: center !important;
    cursor: pointer !important;
}
div[class*="st-key-nav_logo"] button:hover {
    opacity: 0.85 !important;
}
div[class*="st-key-nav_logo"] button > div {
    display: inline-flex !important;
    align-items: center !important;
    gap: 0.65rem !important;
}
div[class*="st-key-nav_logo"] button span {
    display: none !important;
}
div[class*="st-key-nav_logo"] button > div::before {
    content: 'B' !important;
    display: grid !important;
    place-items: center !important;
    width: 38px !important;
    height: 38px !important;
    border-radius: 12px !important;
    background: var(--orange, #ff5a1f) !important;
    color: #fff !important;
    font-family: 'Outfit', sans-serif !important;
    font-weight: 800 !important;
    font-size: 1.25rem !important;
    line-height: 1 !important;
    box-shadow: 0 4px 12px rgba(255, 90, 31, 0.25) !important;
}
div[class*="st-key-nav_logo"] button > div::after {
    content: 'BiteBox' !important;
    font-family: 'Outfit', sans-serif !important;
    font-weight: 800 !important;
    font-size: 1.35rem !important;
    color: var(--ink, #17211b) !important;
    line-height: 1 !important;
    letter-spacing: -0.025em !important;
}
</style>
""", unsafe_allow_html=True)

ICONS={"Burger":"🍔","Cheeseburger":"🍔","Mozzarella Sticks":"🧀","Chicken Burger":"🍗","Veggie Burger":"🌱","Fries":"🍟","Wrap":"🌯","Chicken Nuggets":"🍗","Onion Rings":"🧅","Side Salad":"🥗","Cola":"🥤","Bottled Water":"💧","Chocolate Milkshake":"🥛"}

# Navigate within the same session so signing in never loses the customer's meal.
st.markdown('''<style>
.stButton>button[kind="tertiary"]{background:transparent;border:0;color:#1f6b45;text-decoration:underline;padding:0;min-height:1.8rem}
[data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p {color:#17211b!important;font-weight:700!important}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input {background:#fff!important;color:#17211b!important;caret-color:#17211b}
[data-testid="stTextInput"] [data-baseweb="input"],[data-testid="stNumberInput"] [data-baseweb="input"] {background:#fff!important;border-color:#68736c!important}
[data-testid="stTextInput"] button,[data-testid="stNumberInput"] button {background:#fff!important;color:#17211b!important}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color:#526058!important}
button:focus-visible,a:focus-visible,input:focus-visible {outline:3px solid #1f6b45!important;outline-offset:3px}
.hero{padding:1.8rem 2rem}.hero h1{font-size:clamp(2rem,5vw,3.2rem)}.hero-points{flex-wrap:wrap;gap:.7rem}.section-nav{display:flex;flex-wrap:wrap;gap:1.2rem;padding:.8rem 0}.section-nav a{color:#1f6b45;font-weight:700}.order-now{display:inline-block;margin-top:1rem;background:white;color:#16442d!important;padding:.65rem 1rem;border-radius:10px;font-weight:700;text-decoration:none}
@media(max-width:600px){.hero{padding:1.4rem}.block-container{padding-left:1rem;padding-right:1rem}.nav-note{font-size:.75rem}}
</style>''', unsafe_allow_html=True)
try:
    with st.spinner("Fetching freshly prepared menu..."):
        menu=request_api("GET","/menu")
except APIError as error:
    st.error(str(error));st.info("The ordering service may be waking up. Wait a moment, then refresh.");st.stop()
if "trolley" not in st.session_state:st.session_state["trolley"]={}
removed = set(st.session_state['trolley']) - {item['id'] for item in menu}
if removed:
    for product_id in removed:
        del st.session_state['trolley'][product_id]
    st.warning('An item is no longer on the menu and was removed from your trolley. Please review your order.')

if st.session_state.get('ingredients_page', False):
    show_ingredients_page(menu)
    st.stop()
if st.session_state.get('admin_invite_token'):
    if st.button('🍔 BiteBox', type='tertiary', key='nav_logo_invite'):
        st.session_state.pop('admin_invite_token', None)
        st.rerun()
    show_invitation_registration()
    st.stop()
if st.session_state.get('staff_page', False):
    if st.button('🍔 BiteBox', type='tertiary', key='nav_logo_staff'):
        st.session_state['staff_page'] = False
        st.rerun()
    st.title('BiteBox · Staff')
    notice = st.session_state.pop('order_notice', None)
    if notice:
        st.success(notice)
    show_staff()
    st.stop()
if st.session_state.get('account_page', False):
    if st.button('🍔 BiteBox', type='tertiary', key='nav_logo_account'):
        st.session_state['account_page'] = False
        st.rerun()
    page = st.session_state['account_page']
    registering = page == 'register' and not st.session_state.get('account_session')
    verifying = page == 'verify' and not st.session_state.get('account_session')
    forgot_pwd = page == 'forgot_password' and not st.session_state.get('account_session')
    if registering:
        st.title('Create a customer account')
    elif verifying:
        st.title('Verify your email address')
    elif forgot_pwd:
        st.title('Reset your password')
    else:
        st.title('BiteBox · Your account')
    st.caption('Your trolley is saved while you sign in or create an account.')
    if registering:
        show_registration()
    elif verifying:
        show_email_verification()
    elif forgot_pwd:
        from account_ui import show_forgot_password
        show_forgot_password()
    else:
        show_account()
    st.stop()

col_brand, col_acc = st.columns([1, 2])
with col_brand:
    if st.button('🍔 BiteBox', type='tertiary', key='nav_logo_storefront'):
        st.rerun()
with col_acc:
    session = st.session_state.get('account_session')
    if session:
        user = session.get('user', {})
        role_tag = f" ({user.get('role', '').title()})" if user.get('role') else ""
        account_label = f"Your account{role_tag}"
        if st.button(account_label, type='tertiary', key='open_account'):
            st.session_state['account_page'] = True
            st.rerun()
    else:
        col_c, col_a = st.columns([1.2, 1])
        with col_c:
            if st.button('Customer Sign In', type='tertiary', key='open_account'):
                st.session_state['account_page'] = True
                st.session_state['sign_in_role_selector'] = 'Customer Sign In'
                st.session_state['sign_in_role'] = 'customer'
                st.rerun()
        with col_a:
            if st.button('Admin Sign In', type='tertiary', key='open_admin_login'):
                st.session_state['account_page'] = True
                st.session_state['sign_in_role_selector'] = 'Administrator Sign In'
                st.session_state['sign_in_role'] = 'admin'
                st.rerun()

st.session_state.setdefault('trolley', {})
basket_count = sum(st.session_state['trolley'].values())
st.markdown(f'<nav class="section-nav" aria-label="Store navigation"><a href="#menu">Menu</a><a href="#your-order">Your order ({basket_count})</a><a href="#track-order">Track order</a></nav>', unsafe_allow_html=True)
session = st.session_state.get('account_session')
if session and session['user']['role'] in ('staff', 'admin'):
    if session['user']['role'] == 'admin':
        col_k, col_adm = st.columns([1, 1])
        with col_k:
            if st.button('Kitchen controls', type='tertiary'):
                st.session_state['staff_page'] = True
                st.rerun()
        with col_adm:
            if st.button('Administrator controls', type='tertiary', key='nav_admin_panel'):
                st.session_state['account_page'] = True
                st.session_state['sign_in_role_selector'] = 'Administrator Sign In'
                st.session_state['sign_in_role'] = 'admin'
                st.rerun()
    else:
        if st.button('Kitchen controls', type='tertiary'):
            st.session_state['staff_page'] = True
            st.rerun()

st.markdown("""<div class="site-nav" style="justify-content: flex-end;"><div class="nav-note">Order online · Collect fresh</div></div><section class="hero"><span class="eyebrow">Freshly made · Ready fast</span><h1>Big flavour.<br>Zero fuss.</h1><p>Build your perfect order from our freshly prepared favourites, check out in seconds, and follow it from kitchen to collection.</p><div class="hero-points"><span>✓ Fresh ingredients</span><span>✓ Live order status</span><span>✓ Easy collection</span></div><a class="order-now" href="#menu">Order now</a></section>""",unsafe_allow_html=True)
if os.environ.get("TAKEAWAY_TEMPORARY_DEMO")=="1":st.info("Demo mode: orders are simulated, shared by visitors and may reset when the free service restarts.")
notice=st.session_state.pop("order_notice",None)
if notice:st.success(notice)
st.button("↻ Refresh menu and orders")
st.markdown('<div id="menu"></div><div class="kicker">Explore the menu</div><div class="section-title">Made for every craving</div><div class="section-copy">Add your favourites straight to your trolley.</div>',unsafe_allow_html=True)
for start in range(0,len(menu),4):
    for column,item in zip(st.columns(4),menu[start:start+4]):
        stock=f"{item['stock']} available" if item["stock"] else "Sold out";stock_class="stock" if item["stock"] else "stock sold"
        with column:
            st.markdown(f'<div class="food-card"><div class="food-icon">{ICONS.get(item["name"],"🍽️")}</div><div class="food-name">{item["name"]}</div><div class="food-meta"><span class="food-price">{format_price(item["price_pence"])}</span><span class="{stock_class}">{stock}</span></div></div>',unsafe_allow_html=True)
            amount = st.session_state['trolley'].get(item['id'], 0)
            if st.button(f"Add {item['name']}", key=f"add-{item['id']}", width='stretch',
                         disabled=amount >= min(item['stock'], 50)):
                st.session_state['trolley'][item['id']] = amount + 1
                st.rerun()
            if st.button("View ingredients", key=f"ingredients-{item['id']}", type="tertiary", width="stretch"):
                st.session_state['selected_ingredient_item_id'] = item['id']
                st.session_state['ingredients_page'] = True
                st.rerun()
            if amount:
                st.caption(f'{amount} in your trolley')

st.markdown('<div id="your-order"></div><div class="kicker">Your order</div><div class="section-title">Build your meal</div><div class="section-copy">Adjust quantities, review your trolley, then check out once.</div>',unsafe_allow_html=True)
order_column,trolley_column=st.columns([1.15,.85],gap="large");available=[item for item in menu if item["stock"]>0]
with order_column, st.expander('Quick add multiple items'):
    if available:
        by_id={item["id"]:item for item in available}
        with st.form("trolley_form",clear_on_submit=False):
            item_id=st.selectbox("Choose an item",list(by_id),format_func=lambda value:f"{by_id[value]['name']} · {format_price(by_id[value]['price_pence'])}")
            quantity=st.number_input("Quantity",min_value=1,max_value=50,value=1,step=1)
            submitted=st.form_submit_button("Add to trolley",type="primary",width="stretch")
        if submitted:
            new_quantity=st.session_state["trolley"].get(item_id,0)+quantity
            if new_quantity>by_id[item_id]["stock"]:st.error(f"Only {by_id[item_id]['stock']} × {by_id[item_id]['name']} are currently available.")
            elif new_quantity>50:st.error("A trolley can contain at most 50 of one product.")
            else:st.session_state["trolley"][item_id]=new_quantity;st.rerun()
        st.caption("Stock is confirmed when the complete order is checked out.")
    else:st.info("Everything is currently sold out.")

with trolley_column:
    trolley=st.session_state["trolley"];menu_by_id={item["id"]:item for item in menu}
    st.markdown('<div class="basket"><div class="basket-title">Your trolley</div>',unsafe_allow_html=True)
    if trolley:
        total=0
        for product_id,amount in trolley.items():
            item=menu_by_id[product_id];line=item["price_pence"]*amount;total+=line
            st.markdown(f'<div class="basket-line"><span><strong>{item["name"]}</strong><br><small>Qty {amount}</small></span><strong>{format_price(line)}</strong></div>',unsafe_allow_html=True)
        st.markdown(f'<div class="basket-total"><span>Total</span><span>{format_price(total)}</span></div></div>',unsafe_allow_html=True)
        cols=st.columns(min(len(trolley),2))
        for index,product_id in enumerate(list(trolley)):
            item=menu_by_id[product_id]
            with cols[index%len(cols)]:
                minus, plus = st.columns(2)
                with minus:
                    if st.button(f"− {item['name']}", key=f"decrease-{product_id}", help='Remove one from your trolley', width='stretch'):
                        if trolley[product_id] == 1:
                            del trolley[product_id]
                        else:
                            trolley[product_id] -= 1
                        st.rerun()
                with plus:
                    if st.button(f"+ {item['name']}", key=f"increase-{product_id}", help='Add one to your trolley', width='stretch', disabled=trolley[product_id] >= min(item['stock'], 50)):
                        trolley[product_id] += 1
                        st.rerun()
                if st.button(f"Remove {item['name']}",key=f"remove-{product_id}",width="stretch"):del st.session_state["trolley"][product_id];st.rerun()
        if st.button("Checkout",type="primary",width="stretch"):
            items=[{"item_id":product_id,"quantity":amount} for product_id,amount in trolley.items()]
            signed_in_user_id = (st.session_state.get('account_session') or {}).get('user', {}).get('id')
            checkout_signature = (signed_in_user_id, tuple((item["item_id"], item["quantity"]) for item in items))
            if st.session_state.get("checkout_signature") != checkout_signature:
                st.session_state["checkout_signature"] = checkout_signature
                st.session_state["checkout_token"] = secrets.token_urlsafe(24)
            checkout_token = st.session_state["checkout_token"]
            try:
                with st.spinner("Placing your order with the kitchen..."):
                    order=request_api("POST","/checkout",json={"items":items,"idempotency_key":checkout_token},headers=account_headers())
            except APIError as error:st.error(str(error))
            else:
                st.session_state.pop("checkout_token", None)
                st.session_state.pop("checkout_signature", None)
                if not st.session_state.get('account_session'):
                    st.session_state.setdefault("tracking_codes", {})[order["tracking_code"]] = order["order_id"]
                st.session_state["trolley"]={};st.session_state["order_notice"]=(f"Order #{order['order_id']} placed with {len(order['items'])} item type(s) — {format_price(order['total_pence'])}.");st.rerun()
    else:st.markdown('<div class="empty"><span>🛒</span>Your trolley is empty.<br>Add something delicious to get started.</div></div>',unsafe_allow_html=True)

st.markdown('<div id="track-order"></div><div class="kicker">Order tracking</div><div class="section-title">From kitchen to collection</div><div class="section-copy">This view refreshes automatically while food is being prepared.</div>',unsafe_allow_html=True)
show_tracking()
col_f_staff, col_f_admin = st.columns([1, 1])
with col_f_staff:
    if st.button('Staff access', type='tertiary'):
        st.session_state['staff_page'] = True
        st.rerun()
with col_f_admin:
    if st.button('Admin portal', type='tertiary', key='footer_admin_access'):
        st.session_state['account_page'] = True
        st.session_state['sign_in_role_selector'] = 'Administrator Sign In'
        st.session_state['sign_in_role'] = 'admin'
        st.rerun()
st.markdown('<div class="footer"><strong>BiteBox</strong> · Educational ordering simulation · No payments or real deliveries</div>',unsafe_allow_html=True)
