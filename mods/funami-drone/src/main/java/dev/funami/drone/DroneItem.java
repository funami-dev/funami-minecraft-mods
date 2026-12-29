package dev.funami.drone;

import java.util.function.Consumer;

import net.minecraft.ChatFormatting;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.util.Mth;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.TooltipFlag;
import net.minecraft.world.item.component.TooltipDisplay;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.item.context.UseOnContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;

/** Die eingepackte Drohne. Der Balken zeigt den Akku. */
public class DroneItem extends Item {
	public DroneItem(Properties properties) {
		super(properties);
	}

	static int charge(ItemStack stack) {
		return stack.getOrDefault(DroneMod.CHARGE, Drone.MAX_CHARGE);
	}

	@Override
	public InteractionResult useOn(UseOnContext context) {
		Level level = context.getLevel();
		BlockPos pos = new BlockPlaceContext(context).getClickedPos();
		ItemStack stack = context.getItemInHand();
		Drone drone = new Drone(DroneMod.DRONE, level);
		// Auf Stufen und Teppiche passend aufsetzen statt darüber zu schweben
		Vec3 clicked = context.getClickLocation();
		double y = context.getClickedFace().getStepY() > 0 ? clicked.y : pos.getY();
		drone.snapTo(pos.getX() + 0.5, y, pos.getZ() + 0.5, context.getRotation(), 0.0F);

		if (!level.noCollision(drone, drone.getBoundingBox().deflate(0.01)) || drone.touchesLiquid()) {
			return InteractionResult.FAIL;
		}

		if (!level.isClientSide()) {
			drone.setCharge(charge(stack));
			drone.setOwner(context.getPlayer());
			drone.setCustomName(stack.getCustomName());
			level.addFreshEntity(drone);
			level.playSound(null, drone.getX(), drone.getY(), drone.getZ(), SoundEvents.ARMOR_STAND_PLACE, SoundSource.PLAYERS, 0.6F, 1.6F);
		}

		stack.shrink(1);
		return InteractionResult.SUCCESS;
	}

	@Override
	public boolean isBarVisible(ItemStack stack) {
		return charge(stack) < Drone.MAX_CHARGE;
	}

	@Override
	public int getBarWidth(ItemStack stack) {
		return Mth.ceil(13.0F * charge(stack) / Drone.MAX_CHARGE);
	}

	@Override
	public int getBarColor(ItemStack stack) {
		return Mth.hsvToRgb((float) charge(stack) / Drone.MAX_CHARGE / 3.0F, 1.0F, 1.0F);
	}

	@Override
	public void appendHoverText(ItemStack stack, TooltipContext context, TooltipDisplay display, Consumer<Component> lines, TooltipFlag flag) {
		lines.accept(Component.translatable("funami-drone.battery", Drone.percent(charge(stack))).withStyle(ChatFormatting.GRAY));
	}
}
