// W2-T01: register one sign-extended 24-bit word and its arithmetic half.
module signed_smoke (
    input  wire               clk,
    input  wire               rst_n,
    input  wire signed [23:0] sample_in,
    output reg  signed [24:0] extended,
    output reg  signed [24:0] shifted
);
    // Concatenation is unsigned. Assign it to a signed wire before >>>.
    wire signed [24:0] wide = {sample_in[23], sample_in};

    always @(posedge clk) begin
        if (!rst_n) begin
            extended <= 25'sd0;
            shifted  <= 25'sd0;
        end else begin
            extended <= wide;
            shifted  <= wide >>> 1;
        end
    end
endmodule
