package dev.funami.harvest;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.event.player.UseBlockCallback;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.CropBlock;
import net.minecraft.world.level.block.NetherWartBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.BlockHitResult;

/** Rechtsklick auf reife Pflanzen: ernten und direkt neu pflanzen. */
public class HarvestMod implements ModInitializer {
	@Override
	public void onInitialize() {
		UseBlockCallback.EVENT.register(HarvestMod::onUseBlock);
	}

	private static InteractionResult onUseBlock(Player player, Level level, InteractionHand hand, BlockHitResult hit) {
		if (hand != InteractionHand.MAIN_HAND || player.isSpectator() || player.isSecondaryUseActive()) {
			return InteractionResult.PASS;
		}

		BlockPos pos = hit.getBlockPos();
		BlockState state = level.getBlockState(pos);
		BlockState replanted = replantedState(state);
		ItemStack tool = player.getItemInHand(hand);

		if (replanted == null || !level.mayInteract(player, pos) || !player.mayUseItemAt(pos, hit.getDirection(), tool)) {
			return InteractionResult.PASS;
		}

		if (level instanceof ServerLevel serverLevel) {
			harvest(serverLevel, pos, state, replanted, player, tool);
		}

		return InteractionResult.SUCCESS;
	}

	/** Zustand nach dem Neupflanzen, oder null wenn der Block keine reife Pflanze ist. */
	private static BlockState replantedState(BlockState state) {
		if (state.getBlock() instanceof CropBlock crop && crop.isMaxAge(state)) {
			return crop.getStateForAge(0);
		}

		if (state.getBlock() instanceof NetherWartBlock && state.getValue(NetherWartBlock.AGE) == NetherWartBlock.MAX_AGE) {
			return state.setValue(NetherWartBlock.AGE, 0);
		}

		return null;
	}

	private static void harvest(ServerLevel level, BlockPos pos, BlockState state, BlockState replanted, Player player, ItemStack tool) {
		Item seed = state.getBlock().asItem();
		boolean seedUsed = false;

		for (ItemStack drop : Block.getDrops(state, level, pos, null, player, tool)) {
			// Ein Samen wird fürs Neupflanzen verbraucht.
			if (!seedUsed && drop.getItem() == seed) {
				drop.shrink(1);
				seedUsed = true;
			}

			Block.popResource(level, pos, drop);
		}

		level.setBlock(pos, replanted, Block.UPDATE_ALL);
		level.playSound(null, pos, SoundEvents.CROP_BREAK, SoundSource.BLOCKS, 1.0F, 1.0F);
	}
}
