package dev.funami.mole.client;

import dev.funami.mole.MoleMod;
import net.minecraft.client.model.EntityModel;
import net.minecraft.client.model.geom.ModelLayerLocation;
import net.minecraft.client.model.geom.ModelPart;
import net.minecraft.client.model.geom.PartPose;
import net.minecraft.client.model.geom.builders.CubeListBuilder;
import net.minecraft.client.model.geom.builders.LayerDefinition;
import net.minecraft.client.model.geom.builders.MeshDefinition;
import net.minecraft.client.model.geom.builders.PartDefinition;
import net.minecraft.util.Mth;

public class MoleModel extends EntityModel<MoleRenderState> {
	public static final ModelLayerLocation LAYER = new ModelLayerLocation(MoleMod.id("mole"), "main");

	private final ModelPart head;
	private final ModelPart rightPaw;
	private final ModelPart leftPaw;
	private final ModelPart rightFoot;
	private final ModelPart leftFoot;

	public MoleModel(ModelPart root) {
		super(root);
		head = root.getChild("head");
		rightPaw = root.getChild("right_paw");
		leftPaw = root.getChild("left_paw");
		rightFoot = root.getChild("right_foot");
		leftFoot = root.getChild("left_foot");
	}

	public static LayerDefinition createLayer() {
		MeshDefinition mesh = new MeshDefinition();
		PartDefinition root = mesh.getRoot();
		root.addOrReplaceChild("body", CubeListBuilder.create()
				.texOffs(0, 0).addBox(-3.0F, -5.0F, -4.0F, 6.0F, 5.0F, 9.0F), PartPose.offset(0.0F, 23.5F, 0.0F));
		root.addOrReplaceChild("tail", CubeListBuilder.create()
				.texOffs(22, 14).addBox(-0.5F, -0.5F, 0.0F, 1.0F, 1.0F, 3.0F), PartPose.offset(0.0F, 21.0F, 5.0F));
		root.addOrReplaceChild("head", CubeListBuilder.create()
				.texOffs(0, 14).addBox(-2.0F, -2.0F, -3.0F, 4.0F, 4.0F, 3.0F)
				.texOffs(14, 14).addBox(-1.0F, -0.5F, -5.0F, 2.0F, 2.0F, 2.0F), PartPose.offset(0.0F, 21.0F, -4.0F));
		root.addOrReplaceChild("right_paw", CubeListBuilder.create()
				.texOffs(0, 22).addBox(-3.0F, -0.5F, -2.0F, 3.0F, 1.0F, 4.0F), PartPose.offset(-2.5F, 23.5F, -2.5F));
		root.addOrReplaceChild("left_paw", CubeListBuilder.create()
				.texOffs(0, 22).mirror().addBox(0.0F, -0.5F, -2.0F, 3.0F, 1.0F, 4.0F), PartPose.offset(2.5F, 23.5F, -2.5F));
		root.addOrReplaceChild("right_foot", CubeListBuilder.create()
				.texOffs(14, 22).addBox(-1.5F, -0.5F, -1.5F, 2.0F, 1.0F, 3.0F), PartPose.offset(-2.5F, 23.5F, 3.5F));
		root.addOrReplaceChild("left_foot", CubeListBuilder.create()
				.texOffs(14, 22).mirror().addBox(-0.5F, -0.5F, -1.5F, 2.0F, 1.0F, 3.0F), PartPose.offset(2.5F, 23.5F, 3.5F));
		return LayerDefinition.create(mesh, 32, 32);
	}

	@Override
	public void setupAnim(MoleRenderState state) {
		super.setupAnim(state);
		head.xRot = state.xRot * Mth.DEG_TO_RAD * 0.5F;
		head.yRot = state.yRot * Mth.DEG_TO_RAD * 0.5F;

		float swing = Mth.cos(state.walkAnimationPos * 1.2F) * state.walkAnimationSpeed;

		if (state.digging) {
			swing = Mth.sin(state.ageInTicks * 0.9F);
		}

		rightPaw.yRot = swing * 0.8F;
		leftPaw.yRot = swing * 0.8F;
		rightFoot.yRot = -swing * 0.6F;
		leftFoot.yRot = -swing * 0.6F;
	}
}
