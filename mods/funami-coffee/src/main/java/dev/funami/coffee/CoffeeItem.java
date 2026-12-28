package dev.funami.coffee;

import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;

public class CoffeeItem extends Item {
	/** 1 Lebenspunkt = ein halbes Herz. */
	private static final float HEAL_AMOUNT = 1.0F;

	public CoffeeItem(Properties properties) {
		super(properties);
	}

	@Override
	public ItemStack finishUsingItem(ItemStack stack, Level level, LivingEntity entity) {
		if (!level.isClientSide()) {
			entity.heal(HEAL_AMOUNT);
		}

		return super.finishUsingItem(stack, level, entity);
	}
}
