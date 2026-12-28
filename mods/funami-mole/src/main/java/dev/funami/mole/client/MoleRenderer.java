package dev.funami.mole.client;

import dev.funami.mole.Mole;
import dev.funami.mole.MoleMod;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.MobRenderer;
import net.minecraft.resources.Identifier;

public class MoleRenderer extends MobRenderer<Mole, MoleRenderState, MoleModel> {
	private static final Identifier TEXTURE = MoleMod.id("textures/entity/mole.png");

	public MoleRenderer(EntityRendererProvider.Context context) {
		super(context, new MoleModel(context.bakeLayer(MoleModel.LAYER)), 0.3F);
	}

	@Override
	public Identifier getTextureLocation(MoleRenderState state) {
		return TEXTURE;
	}

	@Override
	public MoleRenderState createRenderState() {
		return new MoleRenderState();
	}

	@Override
	public void extractRenderState(Mole mole, MoleRenderState state, float partialTicks) {
		super.extractRenderState(mole, state, partialTicks);
		state.digging = mole.isDigging();
	}
}
