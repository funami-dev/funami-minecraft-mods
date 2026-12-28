package dev.funami.treefeller;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Queue;
import java.util.Set;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.event.player.PlayerBlockBreakEvents;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.ItemTags;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.LeavesBlock;
import net.minecraft.world.level.block.state.BlockState;

/** Schleichen + Stamm mit der Axt abbauen: der ganze Baum fällt. */
public class TreeFellerMod implements ModInitializer {
	private static final int MAX_LOGS = 256;

	/** Verhindert, dass die von uns abgebauten Blöcke das Event erneut auslösen. */
	private static boolean felling = false;

	@Override
	public void onInitialize() {
		PlayerBlockBreakEvents.AFTER.register((level, player, pos, state, blockEntity) -> {
			if (!felling && player instanceof ServerPlayer serverPlayer && player.isShiftKeyDown()
					&& state.is(BlockTags.LOGS) && holdsAxe(serverPlayer)) {
				fell(level, serverPlayer, pos, state.getBlock());
			}
		});
	}

	private static void fell(Level level, ServerPlayer player, BlockPos start, Block log) {
		List<BlockPos> logs = findTree(level, start, log);
		felling = true;

		try {
			for (BlockPos pos : logs) {
				// Stoppt, sobald die Axt kaputt ist.
				if (!holdsAxe(player)) {
					break;
				}

				// Normaler Abbau durch den Spieler: Drops, Haltbarkeit und Schutzbereiche gelten wie immer.
				player.gameMode.destroyBlock(pos);
			}
		} finally {
			felling = false;
		}
	}

	/** Alle verbundenen Stämme gleicher Art. Leer, wenn keine natürlichen Blätter dran sind (z. B. bei Häusern). */
	private static List<BlockPos> findTree(Level level, BlockPos start, Block log) {
		List<BlockPos> logs = new ArrayList<>();
		Set<BlockPos> seen = new HashSet<>();
		Queue<BlockPos> queue = new ArrayDeque<>();
		boolean hasLeaves = false;
		seen.add(start);
		queue.add(start);

		while (!queue.isEmpty() && logs.size() < MAX_LOGS) {
			BlockPos current = queue.remove();

			for (BlockPos neighbor : BlockPos.betweenClosed(current.offset(-1, -1, -1), current.offset(1, 1, 1))) {
				BlockState state = level.getBlockState(neighbor);

				if (state.hasProperty(LeavesBlock.PERSISTENT) && !state.getValue(LeavesBlock.PERSISTENT)) {
					hasLeaves = true;
				} else if (state.is(log) && logs.size() < MAX_LOGS && seen.add(neighbor.immutable())) {
					logs.add(neighbor.immutable());
					queue.add(neighbor.immutable());
				}
			}
		}

		return hasLeaves ? logs : List.of();
	}

	private static boolean holdsAxe(ServerPlayer player) {
		return player.getMainHandItem().is(ItemTags.AXES);
	}
}
