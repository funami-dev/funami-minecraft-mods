package dev.funami.mole;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.VoxelShape;

/** Flacher Erdhügel über einem Tunneleingang. */
public class MolehillBlock extends Block {
	/** Höhe des Hügels in Blöcken. */
	public static final double HEIGHT = 6.0 / 16.0;

	private static final VoxelShape SHAPE = Block.box(1, 0, 1, 15, 16 * HEIGHT, 15);

	public MolehillBlock(Properties properties) {
		super(properties);
	}

	@Override
	protected VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext context) {
		return SHAPE;
	}
}
