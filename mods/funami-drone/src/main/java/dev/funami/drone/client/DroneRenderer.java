package dev.funami.drone.client;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;

import dev.funami.drone.Drone;
import dev.funami.drone.DroneMod;
import net.minecraft.client.renderer.SubmitNodeCollector;
import net.minecraft.client.renderer.entity.EntityRenderer;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.state.level.CameraRenderState;
import net.minecraft.client.renderer.texture.OverlayTexture;
import net.minecraft.resources.Identifier;
import net.minecraft.util.Mth;
import net.minecraft.world.phys.Vec3;

public class DroneRenderer extends EntityRenderer<Drone, DroneRenderState> {
	private static final Identifier TEXTURE = DroneMod.id("textures/entity/drone.png");
	/** Neigung in Grad bei einem Block pro Tick. */
	private static final double LEAN = 40.0;

	private final DroneModel model;

	public DroneRenderer(EntityRendererProvider.Context context) {
		super(context);
		model = new DroneModel(context.bakeLayer(DroneModel.LAYER));
		shadowRadius = 0.35F;
	}

	@Override
	public DroneRenderState createRenderState() {
		return new DroneRenderState();
	}

	@Override
	public void extractRenderState(Drone drone, DroneRenderState state, float partialTicks) {
		super.extractRenderState(drone, state, partialTicks);
		state.flying = drone.isFlying();
		state.yRot = drone.getYRot(partialTicks);
		state.cameraPitch = drone.getXRot(partialTicks);
		Vec3 lean = drone.leanOld.lerp(drone.lean, partialTicks).yRot(state.yRot * Mth.DEG_TO_RAD);
		state.leanForward = (float) (lean.z * LEAN);
		state.leanSide = (float) (lean.x * LEAN);
	}

	@Override
	public void submit(DroneRenderState state, PoseStack poseStack, SubmitNodeCollector collector, CameraRenderState camera) {
		poseStack.pushPose();
		poseStack.rotateDegrees(Axis.YP, 180.0F - state.yRot);
		poseStack.scale(-1.0F, -1.0F, 1.0F);
		poseStack.translate(0.0F, -1.501F, 0.0F);
		collector.submitModel(model, state, poseStack, TEXTURE, state.lightCoords, OverlayTexture.NO_OVERLAY, state.outlineColor);
		poseStack.popPose();
		super.submit(state, poseStack, collector, camera);
	}
}
