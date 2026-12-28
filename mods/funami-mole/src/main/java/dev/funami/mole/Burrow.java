package dev.funami.mole;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.BlockTags;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.FallingBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.gamerules.GameRules;
import net.minecraft.world.level.levelgen.Heightmap;

/** Der Bau eines Maulwurfs: Revier, Hügel und die Regeln, wo Tunnel entstehen dürfen. */
final class Burrow {
	static final int MAX_HILLS = 4;
	static final int RADIUS = 16;
	static final int MIN_DEPTH = 2;
	static final int MAX_DEPTH = 6;
	/** Obergrenze, damit ein Maulwurf nicht endlos weitergräbt. */
	static final int MAX_DUG = 200;

	private static final int MAX_SEARCH = 1500;

	BlockPos home;
	int dug;
	final List<BlockPos> hills = new ArrayList<>();

	/** Vergisst Hügel, die nicht mehr da sind. */
	void forgetMissingHills(ServerLevel level) {
		hills.removeIf(hill -> level.isLoaded(hill) && !level.getBlockState(hill).is(MoleMod.MOLEHILL));
	}

	/** Fängt an einem neuen Ort von vorne an, wenn der Maulwurf weit weg vom alten Revier ist. */
	void settle(BlockPos pos) {
		if (home == null || horizontalDistance(home, pos) > RADIUS) {
			home = pos;
			dug = 0;
			hills.clear();
		}
	}

	BlockPos nearestHill(BlockPos from) {
		return hills.stream().min((a, b) -> Double.compare(a.distSqr(from), b.distSqr(from))).orElse(null);
	}

	void addHill(ServerLevel level, BlockPos pos) {
		if (hills.size() >= MAX_HILLS) {
			BlockPos oldest = hills.removeFirst();

			if (level.isLoaded(oldest) && level.getBlockState(oldest).is(MoleMod.MOLEHILL)) {
				level.removeBlock(oldest, false);

				if (level.getBlockState(oldest.below()).isAir()) {
					level.setBlockAndUpdate(oldest.below(), Blocks.DIRT.defaultBlockState());
				}
			}
		}

		if (!level.getBlockState(pos).isAir()) {
			level.destroyBlock(pos, true);
		}

		level.setBlockAndUpdate(pos, MoleMod.MOLEHILL.defaultBlockState());
		hills.add(pos);
	}

	/** Weg vom Hügel nach unten in den Bau, oder leer wenn es dort nicht hinuntergeht. */
	List<BlockPos> wayDown(ServerLevel level, BlockPos hill) {
		List<BlockPos> route = new ArrayList<>();

		for (int depth = 0; depth <= MAX_DEPTH; depth++) {
			BlockPos pos = hill.below(depth + 1);

			if (!isOpen(level, pos) && (depth > MIN_DEPTH || !canDig(level, pos) || !wallsClosed(level, pos))) {
				break;
			}

			route.add(pos);
		}

		return route.size() > MIN_DEPTH ? route : List.of();
	}

	/** Neuer Schacht senkrecht nach oben bis zur Oberfläche; das letzte Element ist die Stelle für den Hügel. */
	List<BlockPos> newShaft(ServerLevel level, BlockPos from) {
		List<BlockPos> route = new ArrayList<>();
		int surface = surfaceY(level, from);

		for (int y = from.getY() + 1; y <= surface; y++) {
			BlockPos pos = from.atY(y);

			if (!canDig(level, pos) || !wallsClosed(level, pos)) {
				return List.of();
			}

			route.add(pos);
		}

		BlockPos hill = from.atY(surface + 1);

		if (route.isEmpty() || !canPlaceHill(level, hill)) {
			return List.of();
		}

		route.add(hill);
		return route;
	}

	/** Kürzester Weg durch vorhandene Tunnel zu einem Hügel (letztes Element), oder leer. */
	List<BlockPos> routeToHill(ServerLevel level, BlockPos from) {
		Map<BlockPos, BlockPos> cameFrom = new HashMap<>();
		Deque<BlockPos> queue = new ArrayDeque<>();
		cameFrom.put(from, from);
		queue.add(from);

		while (!queue.isEmpty() && cameFrom.size() < MAX_SEARCH) {
			BlockPos current = queue.remove();

			if (hills.contains(current) && level.getBlockState(current).is(MoleMod.MOLEHILL)) {
				List<BlockPos> route = new ArrayList<>();

				for (BlockPos pos = current; !pos.equals(from); pos = cameFrom.get(pos)) {
					route.add(pos);
				}

				Collections.reverse(route);
				return route;
			}

			for (Direction direction : Direction.values()) {
				BlockPos next = current.relative(direction);

				if (!cameFrom.containsKey(next) && inTerritory(next) && isOpen(level, next)
						&& (hills.contains(next) || next.getY() <= surfaceY(level, next))) {
					cameFrom.put(next, current);
					queue.add(next);
				}
			}
		}

		return List.of();
	}

	/** Kann der Maulwurf unter der Erde von einem Feld ins nächste, entweder laufend oder grabend? */
	boolean canContinue(ServerLevel level, BlockPos from, Direction direction, boolean mayDig) {
		BlockPos next = from.relative(direction);
		int depth = surfaceY(level, next) - next.getY();

		if (!inTerritory(next) || depth < MIN_DEPTH || depth > MAX_DEPTH) {
			return false;
		}

		if (isOpen(level, next)) {
			return true;
		}

		if (!mayDig || dug >= MAX_DUG || !canDig(level, next)) {
			return false;
		}

		// Außer dem Feld, aus dem er kommt, darf nichts offen sein. So bleiben Tunnel immer 1x1 und meiden Höhlen.
		for (Direction side : Direction.values()) {
			if (side != direction.getOpposite() && !isClosed(level, next.relative(side))) {
				return false;
			}
		}

		return true;
	}

	static boolean canDig(ServerLevel level, BlockPos pos) {
		if (!level.isLoaded(pos) || !level.getGameRules().get(GameRules.MOB_GRIEFING)
				|| !level.getBlockState(pos).is(MoleMod.DIGGABLE)
				|| level.getBlockState(pos.above()).getBlock() instanceof FallingBlock) {
			return false;
		}

		for (Direction side : Direction.values()) {
			if (!level.getFluidState(pos.relative(side)).isEmpty()) {
				return false;
			}
		}

		return true;
	}

	static boolean canPlaceHill(ServerLevel level, BlockPos pos) {
		BlockState state = level.getBlockState(pos);
		return state.getFluidState().isEmpty()
				&& (state.isAir() || state.canBeReplaced() || state.is(BlockTags.CROPS) || state.is(BlockTags.FLOWERS));
	}

	/** Freies Feld, durch das der Maulwurf passt. */
	static boolean isOpen(ServerLevel level, BlockPos pos) {
		if (!level.isLoaded(pos)) {
			return false;
		}

		BlockState state = level.getBlockState(pos);
		return state.isAir() || state.is(MoleMod.MOLEHILL);
	}

	/** Höchster fester Block der Säule, Maulwurfshügel zählen nicht mit. */
	static int surfaceY(ServerLevel level, BlockPos pos) {
		if (!level.isLoaded(pos)) {
			return Integer.MIN_VALUE / 2;
		}

		int y = level.getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, pos.getX(), pos.getZ()) - 1;
		return level.getBlockState(pos.atY(y)).is(MoleMod.MOLEHILL) ? y - 1 : y;
	}

	private boolean inTerritory(BlockPos pos) {
		return home != null && horizontalDistance(home, pos) <= RADIUS;
	}

	private static boolean wallsClosed(ServerLevel level, BlockPos pos) {
		return Direction.Plane.HORIZONTAL.stream().allMatch(side -> isClosed(level, pos.relative(side)));
	}

	private static boolean isClosed(ServerLevel level, BlockPos pos) {
		return level.isLoaded(pos) && level.getBlockState(pos).isCollisionShapeFullBlock(level, pos)
				|| level.isLoaded(pos) && level.getBlockState(pos).is(MoleMod.DIGGABLE);
	}

	private static int horizontalDistance(BlockPos a, BlockPos b) {
		return Math.max(Math.abs(a.getX() - b.getX()), Math.abs(a.getZ() - b.getZ()));
	}
}
