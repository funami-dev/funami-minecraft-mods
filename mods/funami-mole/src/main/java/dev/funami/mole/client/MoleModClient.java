package dev.funami.mole.client;

import dev.funami.mole.MoleMod;
import net.fabricmc.api.ClientModInitializer;
import net.minecraft.client.renderer.entity.EntityRenderers;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;

public class MoleModClient implements ClientModInitializer {
	@Override
	public void onInitializeClient() {
		ModelLayerRegistry.registerModelLayer(MoleModel.LAYER, MoleModel::createLayer);
		EntityRenderers.register(MoleMod.MOLE, MoleRenderer::new);
	}
}
