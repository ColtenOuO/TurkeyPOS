import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { ShoppingCart, Fish, Trash2, ChevronRight, LogOut, ArrowLeft, Store, Calculator, X } from 'lucide-react';
import type { Category, Product, CartItem, ProductOption } from '../types';
import SelectionModal from '../components/SelectionModal';
import VirtualKeyboard from '../components/VirtualKeyboard';
import SuccessModal from '../components/SuccessModal';
import { SHOP_NAME, SHOP_TAGLINE, categoryIcon, formatPrice } from '../brand';
import { useMediaQuery } from '../hooks/useMediaQuery';

const API_BASE = import.meta.env.VITE_API_BASE || "/api/v1";

const POS: React.FC = () => {
    const [menu, setMenu] = useState<Category[]>([]);
    const [cart, setCart] = useState<CartItem[]>([]);
    const [selectedProduct, setSelectedProduct] = useState<Product | null>(null);
    const [selectedCategory, setSelectedCategory] = useState<Category | null>(null);
    const [loading, setLoading] = useState<boolean>(true);
    const [tableNumber, setTableNumber] = useState<string>("");
    const [showKeyboard, setShowKeyboard] = useState<boolean>(false);
    const [showCalcKeyboard, setShowCalcKeyboard] = useState<boolean>(false);
    const [showSuccess, setShowSuccess] = useState<boolean>(false);
    const [isTakeout, setIsTakeout] = useState<boolean>(false);
    const [receivedAmount, setReceivedAmount] = useState<string>("");
    const [showCart, setShowCart] = useState<boolean>(false);
    // 手機尺寸改用精簡版的品項選擇視窗
    const isCompact = useMediaQuery('(max-width: 767px)');

    useEffect(() => {
        const fetchMenu = async () => {
            try {
                const res = await axios.get<Category[]>(`${API_BASE}/menu/`);
                setMenu(res.data);
            } catch (err) {
                console.error(err);
            } finally {
                setLoading(false);
            }
        };
        fetchMenu();
    }, []);

    const handleProductClick = (product: Product) => {
        setSelectedProduct(product);
    };

    const confirmSelection = (options: ProductOption[], quantity: number, customPrice: number | null) => {
        if (!selectedProduct) return;

        const extraPrice = options.reduce((sum, opt) => sum + opt.price_delta, 0);
        // 自訂單價即最終單價，不再加選項加價 (與後端計算一致)
        const totalUnitPrice = customPrice ?? selectedProduct.base_price + extraPrice;

        const newItem: CartItem = {
            ...selectedProduct,
            total_unit_price: totalUnitPrice,
            custom_price: customPrice,
            base_price: selectedProduct.base_price,
            quantity: quantity,
            selected_option_ids: options.map(o => o.id)
        };

        setCart(prev => [...prev, newItem]);
        setSelectedProduct(null);
    };

    const handleCheckout = async () => {
        if (cart.length === 0) return;
        try {
            if (!tableNumber && !isTakeout) {
                alert("內用請輸入桌號，或選擇外帶");
                return;
            }
            const orderPayload = {
                table_number: isTakeout ? "Takeout" : tableNumber,
                order_type: isTakeout ? "takeout" : "dine_in",
                items: cart.map(item => ({
                    product_id: item.id,
                    quantity: item.quantity,
                    option_ids: item.selected_option_ids,
                    custom_price: item.custom_price
                }))
            };
            await axios.post(`${API_BASE}/orders/`, orderPayload);
            setShowSuccess(true);
            setCart([]);
            setTableNumber(""); // Reset table number after order
            setIsTakeout(false); // Reset to dine-in
            setReceivedAmount(""); // Reset calculator
            setSelectedCategory(null); // Return to category view
            setShowCart(false);
        } catch (err) {
            alert("送單失敗");
            console.error(err);
        }
    };

    if (loading) return (
        <div className="h-[100dvh] w-full flex items-center justify-center seafood-bg font-black text-orange-500 text-xl">
            載入中... (LOADING)
        </div>
    );

    const total = cart.reduce((s, i) => s + (i.total_unit_price * i.quantity), 0);
    const itemCount = cart.reduce((s, i) => s + i.quantity, 0);
    const change = Number(receivedAmount) ? Number(receivedAmount) - total : 0;

    /** 購物車內容：桌機顯示在右側欄，平板 / 手機顯示在底部抽屜 */
    const renderCartPanel = (inDrawer: boolean) => (
        <>
            <div className="p-5 xl:p-8 border-b border-slate-100 bg-white/50">
                <div className="flex items-center justify-between">
                    <h2 className="font-black text-2xl xl:text-3xl flex items-center gap-3 text-slate-800">
                        <ShoppingCart className="text-orange-500 fill-orange-500 w-8 h-8 xl:w-10 xl:h-10" />
                        目前訂單
                    </h2>
                    {inDrawer && (
                        <button
                            onClick={() => setShowCart(false)}
                            className="p-2 rounded-full text-slate-400 hover:bg-slate-100 transition-colors"
                            title="關閉"
                        >
                            <X size={26} />
                        </button>
                    )}
                </div>

                <div className="mt-4 xl:mt-6 flex bg-slate-100 p-1 rounded-xl">
                    <button
                        className={`flex-1 py-2.5 xl:py-3 rounded-lg font-bold transition-all text-base xl:text-lg ${!isTakeout ? 'bg-white text-slate-800 shadow-sm' : 'text-slate-400'}`}
                        onClick={() => setIsTakeout(false)}
                    >
                        內用 (Dine-in)
                    </button>
                    <button
                        className={`flex-1 py-2.5 xl:py-3 rounded-lg font-bold transition-all text-base xl:text-lg ${isTakeout ? 'bg-white text-blue-600 shadow-sm' : 'text-slate-400'}`}
                        onClick={() => setIsTakeout(true)}
                    >
                        外帶 (Takeout)
                    </button>
                </div>

                {!isTakeout && (
                    <div className="mt-4">
                        <label className="block text-xs font-bold text-slate-400 uppercase tracking-wider mb-2">桌號 (Table)</label>
                        <input
                            type="text"
                            value={tableNumber}
                            readOnly
                            onClick={() => setShowKeyboard(true)}
                            placeholder="點擊輸入"
                            className="w-full bg-slate-100 border-none rounded-xl px-4 py-3 font-bold text-slate-800 focus:ring-2 focus:ring-orange-500 focus:bg-white transition-all outline-none cursor-pointer caret-transparent text-lg xl:text-xl"
                        />
                    </div>
                )}
            </div>

            <div className="flex-1 min-h-0 p-4 xl:p-6 overflow-y-auto space-y-3 xl:space-y-4 custom-scrollbar">
                {cart.length === 0 && (
                    <div className="h-full min-h-24 flex items-center justify-center text-slate-300 font-bold">
                        尚未點餐
                    </div>
                )}
                {cart.map((item, i) => {
                    const selectedOptions = item.options.filter(opt => item.selected_option_ids.includes(opt.id));
                    return (
                        <div key={i} className="p-4 xl:p-6 bg-white rounded-2xl xl:rounded-[2rem] border border-slate-100 shadow-sm relative group hover:shadow-md transition-shadow">
                            <div className="font-black text-lg xl:text-xl text-slate-800 pr-20">{item.name}</div>
                            <div className="flex flex-wrap gap-2 mt-2 pr-8">
                                <span className="bg-white px-3 py-1 rounded-full text-xs font-black text-slate-500 border border-slate-200">
                                    x {item.quantity}
                                </span>
                                {selectedOptions.map(opt => (
                                    <span key={opt.id} className="bg-orange-50 px-3 py-1 rounded-full text-xs font-black text-orange-600 border border-orange-100">
                                        + {opt.name}
                                    </span>
                                ))}
                            </div>
                            {/* 觸控螢幕沒有 hover，刪除鈕要一直顯示 */}
                            <button
                                onClick={() => setCart(cart.filter((_, idx) => idx !== i))}
                                className="absolute right-4 bottom-4 xl:right-6 xl:bottom-6 text-slate-300 hover:text-red-500 transition-colors [@media(hover:hover)]:opacity-0 group-hover:opacity-100"
                                title="刪除"
                            >
                                <Trash2 size={20} />
                            </button>
                            <div className="absolute right-4 top-4 xl:right-6 xl:top-6 text-xl xl:text-2xl font-black text-slate-900">
                                {item.custom_price != null
                                    ? <span className="text-orange-600">${item.total_unit_price * item.quantity}*</span>
                                    : item.total_unit_price > 0 ? `$${item.total_unit_price * item.quantity}` : '時價'}
                            </div>
                        </div>
                    );
                })}
            </div>

            <div className="p-5 xl:p-8 bg-white/50 backdrop-blur border-t border-slate-100">
                {/* Change Calculator */}
                <div className="mb-4 xl:mb-6 bg-slate-50 p-4 xl:p-5 rounded-2xl border border-slate-100">
                    <div className="flex justify-between items-center mb-3">
                        <span className="text-slate-500 font-bold flex items-center gap-2">
                            <Calculator size={18} /> 收到金額
                        </span>
                        <div
                            onClick={() => setShowCalcKeyboard(true)}
                            className="w-32 bg-white px-4 py-2 rounded-xl text-right font-black text-slate-800 shadow-sm border border-slate-200 cursor-pointer hover:border-orange-300 transition-colors text-lg xl:text-xl"
                        >
                            {receivedAmount || <span className="text-slate-300 text-base">輸入</span>}
                        </div>
                    </div>
                    <div className="flex justify-between items-center pt-3 border-t border-slate-200">
                        <span className="text-slate-500 font-bold">找零 (Change)</span>
                        <span className={`text-xl xl:text-2xl font-black ${change < 0 ? 'text-red-500' : 'text-green-600'}`}>
                            ${change}
                        </span>
                    </div>
                </div>

                <div className="flex justify-between items-end mb-4 xl:mb-8">
                    <span className="text-slate-400 font-black text-base xl:text-lg">總金額 (TOTAL)</span>
                    <span className="text-4xl xl:text-6xl font-black text-slate-900 tracking-tighter">
                        <span className="text-2xl xl:text-3xl text-orange-500 mr-2">$</span>
                        {total}
                    </span>
                </div>
                <button onClick={handleCheckout} disabled={cart.length === 0}
                    className="w-full bg-gradient-to-r from-orange-600 to-amber-500 text-white py-4 xl:py-6 rounded-2xl xl:rounded-[2rem] font-black text-xl xl:text-2xl shadow-xl shadow-orange-200 hover:shadow-2xl hover:shadow-orange-300/50 active:scale-[0.98] disabled:from-slate-200 disabled:to-slate-300 disabled:shadow-none disabled:text-slate-400 transition-all flex items-center justify-center gap-3">
                    結帳 (CHECKOUT) <ChevronRight strokeWidth={4} />
                </button>
            </div>
        </>
    );

    return (
        <div className="flex h-[100dvh] seafood-bg overflow-hidden font-sans">
            {/* 手機 / 平板底部有訂單列，預留空間 */}
            <main className="flex-1 min-w-0 p-4 sm:p-6 xl:p-8 pb-28 lg:pb-8 overflow-y-auto">
                <header className="mb-5 sm:mb-8 flex items-start justify-between gap-3">
                    <div className="shop-sign rounded-2xl sm:rounded-3xl px-4 py-3 sm:px-6 sm:py-4 xl:px-8 xl:py-5 flex items-center gap-3 sm:gap-5 min-w-0">
                        <div className="w-11 h-11 sm:w-14 sm:h-14 xl:w-16 xl:h-16 rounded-full bg-amber-300 flex items-center justify-center shadow-inner shrink-0">
                            <Fish className="text-orange-700 w-6 h-6 sm:w-8 sm:h-8 xl:w-10 xl:h-10" strokeWidth={2.5} />
                        </div>
                        <div className="min-w-0">
                            <h1 className="shop-sign-title text-2xl sm:text-4xl xl:text-5xl font-black whitespace-nowrap">{SHOP_NAME}</h1>
                            <p className="hidden sm:block text-amber-100/90 font-bold mt-1 tracking-widest text-sm">{SHOP_TAGLINE}</p>
                        </div>
                    </div>
                    <div className="flex gap-2 sm:gap-4 shrink-0">
                        <button
                            onClick={() => window.open('/kitchen', '_blank')}
                            className="p-3 sm:px-6 bg-white rounded-xl shadow-md text-slate-600 font-bold hover:bg-slate-50 border border-slate-200 transition-colors flex items-center gap-2"
                            title="管理訂單"
                        >
                            <Store size={20} /> <span className="hidden sm:inline">管理訂單</span>
                        </button>
                        <button
                            onClick={() => {
                                if (confirm("確定要登出分店系統嗎？")) {
                                    localStorage.removeItem('token');
                                    window.location.href = "/store-login";
                                }
                            }}
                            className="p-3 bg-white rounded-xl shadow-md text-slate-400 hover:text-red-500 hover:bg-red-50 transition-colors"
                            title="登出"
                        >
                            <LogOut size={22} />
                        </button>
                    </div>
                </header>

                {selectedCategory ? (
                    // Product View
                    <div className="animate-in fade-in slide-in-from-right duration-300">
                        <div className="mb-5 sm:mb-8 flex items-center gap-3 sm:gap-4">
                            <button
                                onClick={() => setSelectedCategory(null)}
                                className="w-11 h-11 sm:w-14 sm:h-14 shrink-0 bg-white rounded-full shadow-md flex items-center justify-center text-slate-500 hover:text-slate-800 hover:scale-110 transition-all"
                            >
                                <ArrowLeft className="w-6 h-6 sm:w-7 sm:h-7" strokeWidth={3} />
                            </button>
                            <h2 className="text-2xl sm:text-4xl font-black text-slate-800 flex items-center gap-3 sm:gap-4">
                                <span className="w-2 h-8 sm:w-3 sm:h-12 bg-gradient-to-b from-orange-500 to-amber-500 rounded-full shadow-lg shadow-orange-200"></span>
                                {selectedCategory.name}
                            </h2>
                        </div>

                        {/* 依可用寬度自動決定欄數 */}
                        <div className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] sm:grid-cols-[repeat(auto-fill,minmax(200px,1fr))] xl:grid-cols-[repeat(auto-fill,minmax(240px,1fr))] gap-3 sm:gap-5 xl:gap-6">
                            {selectedCategory.products.map(p => (
                                <button key={p.id} onClick={() => handleProductClick(p)}
                                    className="group relative bg-white/80 backdrop-blur-sm p-4 sm:p-6 xl:p-8 rounded-2xl sm:rounded-[2rem] xl:rounded-[2.5rem] border border-white shadow-xl shadow-slate-200/50 hover:shadow-2xl hover:shadow-orange-200/50 transition-all duration-300 text-left hover:-translate-y-1 overflow-hidden h-full flex flex-col justify-between">
                                    <div className="absolute inset-0 bg-gradient-to-br from-orange-50/0 to-orange-50/50 opacity-0 group-hover:opacity-100 transition-opacity" />
                                    <div className="relative z-10 w-full h-full flex flex-col">
                                        <div className="font-black text-lg sm:text-xl xl:text-2xl mb-3 sm:mb-4 text-slate-800 group-hover:text-orange-600 transition-colors leading-tight">{p.name}</div>
                                        <div className="flex items-center justify-between gap-2 mt-auto">
                                            <div className={`text-xl sm:text-2xl xl:text-3xl font-black transition-colors ${p.base_price > 0 ? 'text-slate-900 group-hover:text-orange-500' : 'text-blue-600'}`}>{formatPrice(p.base_price)}</div>
                                            <div className="w-9 h-9 sm:w-12 sm:h-12 shrink-0 rounded-full bg-slate-100 flex items-center justify-center group-hover:bg-orange-500 group-hover:text-white transition-all shadow-sm">
                                                <ChevronRight className="w-5 h-5 sm:w-6 sm:h-6" />
                                            </div>
                                        </div>
                                    </div>
                                </button>
                            ))}
                        </div>
                    </div>
                ) : (
                    // Category View
                    <div className="animate-in fade-in slide-in-from-left duration-300">
                        <h2 className="text-xl sm:text-3xl font-black mb-4 sm:mb-8 text-slate-600 ml-1 sm:ml-2">今日菜單・請選擇分類</h2>
                        <div className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] sm:grid-cols-[repeat(auto-fill,minmax(220px,1fr))] xl:grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-3 sm:gap-6 xl:gap-8">
                            {menu.map(cat => {
                                const Icon = categoryIcon(cat.name);
                                return (
                                    <button key={cat.id} onClick={() => setSelectedCategory(cat)}
                                        className="group relative overflow-hidden bg-white p-5 sm:p-8 xl:p-12 rounded-2xl sm:rounded-[2rem] xl:rounded-[3rem] border-2 border-transparent border-t-4 sm:border-t-8 border-t-orange-600 hover:border-amber-300 hover:border-t-orange-600 shadow-xl shadow-slate-200 hover:shadow-2xl hover:shadow-orange-100 transition-all duration-300 text-left hover:-translate-y-2">
                                        <div className="relative z-10 font-black text-xl sm:text-3xl xl:text-4xl mb-1 sm:mb-2 text-slate-800 group-hover:text-orange-600 transition-colors">{cat.name}</div>
                                        <div className="relative z-10 text-sm sm:text-base text-slate-400 font-bold group-hover:text-orange-400 transition-colors">{cat.products.length} 道菜</div>
                                        <div className="absolute top-3 right-3 sm:top-6 sm:right-6 xl:top-8 xl:right-8 text-orange-600 opacity-10 group-hover:opacity-25 group-hover:rotate-6 transition-all">
                                            <Icon className="w-14 h-14 sm:w-20 sm:h-20 xl:w-24 xl:h-24" />
                                        </div>
                                    </button>
                                );
                            })}
                        </div>
                    </div>
                )}
            </main>

            {/* 桌機：右側購物車 */}
            <aside className="hidden lg:flex w-[360px] xl:w-[420px] 2xl:w-[480px] shrink-0 bg-white/90 backdrop-blur-xl border-l border-white shadow-2xl flex-col z-20">
                {renderCartPanel(false)}
            </aside>

            {/* 手機 / 平板：底部訂單列 */}
            <div className="lg:hidden fixed inset-x-0 bottom-0 z-30 p-3 sm:p-4 bg-white/95 backdrop-blur border-t border-slate-200 shadow-[0_-8px_24px_-12px_rgba(0,0,0,0.25)]">
                <button
                    onClick={() => setShowCart(true)}
                    className="w-full flex items-center justify-between gap-3 bg-gradient-to-r from-orange-600 to-amber-500 text-white rounded-2xl px-5 py-3.5 sm:py-4 font-black shadow-lg shadow-orange-200 active:scale-[0.98] transition-all"
                >
                    <span className="flex items-center gap-2 text-lg">
                        <ShoppingCart size={22} /> 查看訂單
                        <span className="bg-white/25 rounded-full px-2.5 py-0.5 text-sm">{itemCount}</span>
                    </span>
                    <span className="text-2xl">${total}</span>
                </button>
            </div>

            {/* 手機 / 平板：購物車抽屜 */}
            {showCart && (
                <div className="lg:hidden fixed inset-0 z-40 flex flex-col justify-end">
                    <div className="absolute inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={() => setShowCart(false)} />
                    <div className="relative bg-white rounded-t-3xl max-h-[92dvh] w-full sm:max-w-xl sm:mx-auto flex flex-col shadow-2xl animate-in slide-in-from-bottom duration-200">
                        {renderCartPanel(true)}
                    </div>
                </div>
            )}

            {selectedProduct && (
                <SelectionModal
                    product={selectedProduct}
                    compact={isCompact}
                    allowCustomPrice
                    onClose={() => setSelectedProduct(null)}
                    onConfirm={confirmSelection}
                />
            )}

            {showKeyboard && (
                <VirtualKeyboard
                    title="輸入桌號 (Table Number)"
                    initialValue={tableNumber}
                    onClose={() => setShowKeyboard(false)}
                    onConfirm={(val) => {
                        setTableNumber(val);
                        setShowKeyboard(false);
                    }}
                    mode="alphanumeric"
                />
            )}

            {showCalcKeyboard && (
                <VirtualKeyboard
                    title="輸入收到金額 (Received)"
                    initialValue={receivedAmount}
                    onClose={() => setShowCalcKeyboard(false)}
                    onConfirm={(val) => {
                        setReceivedAmount(val);
                        setShowCalcKeyboard(false);
                    }}
                    mode="numeric"
                />
            )}

            {showSuccess && (
                <SuccessModal
                    message="訂單已送出! (Order Submitted)"
                    onClose={() => setShowSuccess(false)}
                />
            )}
        </div>
    );
};

export default POS;
