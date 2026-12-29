package dev.funami.drone.client;

import dev.funami.drone.DroneMod;
import net.minecraft.client.model.EntityModel;
import net.minecraft.client.model.geom.ModelLayerLocation;
import net.minecraft.client.model.geom.ModelPart;
import net.minecraft.client.model.geom.PartPose;
import net.minecraft.client.model.geom.builders.CubeListBuilder;
import net.minecraft.client.model.geom.builders.LayerDefinition;
import net.minecraft.client.model.geom.builders.MeshDefinition;
import net.minecraft.client.model.geom.builders.PartDefinition;
import net.minecraft.util.Mth;

/** Blickt nach -Z. Boden ist bei y = 24. */
public class DroneModel extends EntityModel<DroneRenderState> {
	public static final ModelLayerLocation LAYER = new ModelLayerLocation(DroneMod.id("drone"), "main");

	private static final float ROTOR_SPEED = 1.9F;
	private static final String[] CORNERS = {"front_right", "front_left", "back_right", "back_left"};

	private final ModelPart frame;
	private final ModelPart camera;
	private final ModelPart[] rotors = new ModelPart[4];

	public DroneModel(ModelPart root) {
		super(root);
		frame = root.getChild("frame");
		camera = frame.getChild("camera");

		for (int i = 0; i < 4; i++) {
			rotors[i] = frame.getChild(CORNERS[i] + "_rotor");
		}
	}

	public static LayerDefinition createLayer() {
		MeshDefinition mesh = new MeshDefinition();
		PartDefinition frame = mesh.getRoot().addOrReplaceChild("frame", CubeListBuilder.create()
				.texOffs(0, 0).addBox(-2.5F, -1.5F, -4.0F, 5.0F, 2.0F, 8.0F)
				.texOffs(0, 10).addBox(-1.5F, -2.5F, -2.0F, 3.0F, 1.0F, 5.0F)
				// Kufen
				.texOffs(16, 10).addBox(-3.0F, 2.0F, -3.0F, 1.0F, 1.0F, 6.0F)
				.texOffs(16, 10).addBox(2.0F, 2.0F, -3.0F, 1.0F, 1.0F, 6.0F)
				.texOffs(0, 16).addBox(-3.0F, 0.0F, -0.5F, 1.0F, 2.0F, 1.0F)
				.texOffs(0, 16).addBox(2.0F, 0.0F, -0.5F, 1.0F, 2.0F, 1.0F), PartPose.offset(0.0F, 21.0F, 0.0F));

		frame.addOrReplaceChild("camera", CubeListBuilder.create()
				.texOffs(26, 0).addBox(-1.0F, -1.0F, -2.0F, 2.0F, 2.0F, 2.0F), PartPose.offset(0.0F, 0.8F, -3.6F));

		for (int i = 0; i < 4; i++) {
			int side = i % 2 == 0 ? -1 : 1;
			int end = i < 2 ? -1 : 1;
			frame.addOrReplaceChild(CORNERS[i] + "_arm", CubeListBuilder.create()
					.texOffs(0, 20).addBox(-0.5F, -0.5F, 0.0F, 1.0F, 1.0F, 7.0F),
					PartPose.offsetAndRotation(side * 1.5F, -0.6F, end * 2.0F, 0.0F, side * (end < 0 ? 130.0F : 50.0F) * Mth.DEG_TO_RAD, 0.0F));
			frame.addOrReplaceChild(CORNERS[i] + "_motor", CubeListBuilder.create()
					// Vorne grün, hinten rot, wie Positionslichter
					.texOffs(end < 0 ? 16 : 24, 20).addBox(-1.0F, -2.0F, -1.0F, 2.0F, 2.0F, 2.0F),
					PartPose.offset(side * 6.3F, 0.0F, end * 6.0F));
			frame.addOrReplaceChild(CORNERS[i] + "_rotor", CubeListBuilder.create()
					.texOffs(0, 28).addBox(-4.0F, 0.0F, -0.5F, 8.0F, 0.4F, 1.0F),
					PartPose.offset(side * 6.3F, -2.5F, end * 6.0F));
		}

		return LayerDefinition.create(mesh, 64, 32);
	}

	@Override
	public void setupAnim(DroneRenderState state) {
		super.setupAnim(state);
		frame.xRot = state.leanForward * Mth.DEG_TO_RAD;
		frame.zRot = state.leanSide * Mth.DEG_TO_RAD;
		camera.xRot = state.cameraPitch * Mth.DEG_TO_RAD - frame.xRot;

		for (int i = 0; i < 4; i++) {
			float direction = i == 0 || i == 3 ? 1.0F : -1.0F;
			rotors[i].yRot = direction * (state.flying ? state.ageInTicks * ROTOR_SPEED : 0.6F + i);
		}
	}
}
