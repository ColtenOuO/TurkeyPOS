// frontend/src/brand.tsx
// 店家品牌與菜單顯示的共用設定（海鮮熱炒店）
import { Fish, Flame, Soup, Salad, Shell, CookingPot, Drumstick, type LucideIcon } from 'lucide-react';

export const SHOP_NAME = '阿不拉海鮮';
export const SHOP_TAGLINE = '基隆在地食材・活海鮮現點現炒';

/** 依分類名稱挑一個對應的圖示 */
export const categoryIcon = (name: string): LucideIcon => {
    if (/湯/.test(name)) return Soup;
    if (/涼拌|川燙|沙拉/.test(name)) return Salad;
    if (/炸/.test(name)) return Drumstick;
    if (/時價|活/.test(name)) return Shell;
    if (/蒸|燉|大菜|紅燒/.test(name)) return CookingPot;
    if (/炒/.test(name)) return Flame;
    return Fish;
};

/** 價格為 0 的品項視為「時價」 */
export const formatPrice = (price: number): string => (price > 0 ? `$${price}` : '時價');
